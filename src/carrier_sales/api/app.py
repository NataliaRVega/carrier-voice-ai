import os
import hmac
import time
from typing import Annotated

from fastapi import Depends, Header
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from decimal import Decimal
from carrier_sales.domain.states import CallState
from carrier_sales.workflow.session_store import (
    get_or_create_session,
    get_session, transactional, is_reserved, reserve,
)

from carrier_sales.integrations.fmcsa import verify_carrier
from carrier_sales.integrations.otp import send_otp, verify_otp
from carrier_sales.integrations.tms.mock_tms import (
    search_loads,
    get_load,
    book_load,
)
from carrier_sales.policy.negotiation import evaluate_carrier_offer
from carrier_sales.integrations.senior_rep import queue_for_senior_rep


app = FastAPI(
    title="CarrierVoice AI — sandbox",
    version="0.2.0",
)




def require_api_token(
    authorization: str | None = Header(default=None),
    x_conversation_id: str | None = Header(default=None),
) -> str | None:
    api_token = os.getenv("CARRIER_SALES_API_TOKEN")
    if not api_token or api_token in {"change-me", "dev-secret-token"}:
        raise HTTPException(503, "API_TOKEN_NOT_CONFIGURED")
    if not authorization or not hmac.compare_digest(authorization.encode(), f"Bearer {api_token}".encode()):
        raise HTTPException(401, "UNAUTHORIZED")
    # This copy is intentionally mock-only; legacy network writes are unsafe here.
    if os.getenv("TMS_MODE", "mock") != "mock":
        raise HTTPException(503, "SANDBOX_ONLY")
    if not x_conversation_id and os.getenv("CARRIER_ALLOW_LOCAL_CALL_ID") != "1":
        raise HTTPException(403, "CONVERSATION_HEADER_REQUIRED")
    return x_conversation_id


class ToolRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    call_id: Annotated[str, Field(min_length=1, max_length=128)]


ShortText = Annotated[str, Field(min_length=1, max_length=128)]


class VerifyCarrierRequest(ToolRequest):
    mc_number: Annotated[str, Field(pattern=r'^\d{1,12}$')]

class SendOTPRequest(ToolRequest):
    destination: ShortText

class VerifyOTPRequest(ToolRequest):
    code: Annotated[str, Field(pattern=r'^\d{6}$')]

class SearchLoadsRequest(ToolRequest):
    origin: ShortText | None = None
    destination: ShortText | None = None
    equipment_type: ShortText | None = None

class SelectLoadRequest(ToolRequest):
    load_id: ShortText

class NegotiateRateRequest(ToolRequest):
    carrier_offer: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2, allow_inf_nan=False)]

class BookLoadRequest(ToolRequest):
    carrier_confirmed: StrictBool

class HandoffRequest(ToolRequest):
    pass


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
    }


@app.post("/verify-carrier")
@transactional
def verify_carrier_endpoint(
    request: VerifyCarrierRequest,
    _: str | None = Depends(require_api_token),
) -> dict:
    session = get_or_create_session(request.call_id)

    if session.state != CallState.START:
        raise HTTPException(
            status_code=409,
            detail=f"INVALID_STATE:{session.state.value}",
        )

    session.carrier_mc = request.mc_number

    session.log_event(
        event_type="FMCSA_CHECK_STARTED",
    )

    session.move_to(CallState.FMCSA_PENDING)

    result = verify_carrier(request.mc_number)

    if result.active_authority:
        session.fmcsa_verified = True

        session.log_event(
            event_type="FMCSA_VERIFIED",
            outcome="SUCCESS",
        )

        session.move_to(CallState.OTP_PENDING)

        return {
            "eligible": True,
            "status": "ACTIVE",
            "state": session.state.value,
        }

    session.fmcsa_verified = False

    session.log_event(
        event_type="FMCSA_REJECTED",
        outcome="FAILED",
    )

    session.move_to(CallState.FAILED)

    return {
        "eligible": False,
        "status": "INACTIVE",
        "state": session.state.value,
    }


@app.post("/send-otp")
@transactional
def send_otp_endpoint(
    request: SendOTPRequest,
    _: str | None = Depends(require_api_token),
) -> dict:
    session = get_session(request.call_id)

    if session is None:
        raise HTTPException(
            status_code=404,
            detail="SESSION_NOT_FOUND",
        )

    if session.state != CallState.OTP_PENDING:
        raise HTTPException(
            status_code=409,
            detail=f"INVALID_STATE:{session.state.value}",
        )

    if not session.fmcsa_verified:
        raise HTTPException(
            status_code=403,
            detail="FMCSA_VERIFICATION_REQUIRED",
        )

    if request.destination.lower() != "test@example.com":
        raise HTTPException(400, "USE_SYNTHETIC_DEMO_CONTACT")
    if session.otp_sent_at is not None:
        raise HTTPException(409, "OTP_ALREADY_SENT")
    send_otp(request.destination)
    session.otp_sent_at = time.time()

    session.log_event(
        event_type="OTP_SENT",
        outcome="SUCCESS",
    )

    return {
        "sent": True,
        "state": session.state.value,
    }


@app.post("/verify-otp")
@transactional
def verify_otp_endpoint(
    request: VerifyOTPRequest,
    _: str | None = Depends(require_api_token),
) -> dict:
    session = get_session(request.call_id)

    if session is None:
        raise HTTPException(
            status_code=404,
            detail="SESSION_NOT_FOUND",
        )

    if session.state != CallState.OTP_PENDING:
        raise HTTPException(
            status_code=409,
            detail=f"INVALID_STATE:{session.state.value}",
        )

    if not session.fmcsa_verified:
        raise HTTPException(
            status_code=403,
            detail="FMCSA_VERIFICATION_REQUIRED",
        )

    if session.otp_sent_at is None:
        raise HTTPException(409, "OTP_NOT_SENT")
    if time.time() - session.otp_sent_at > 300:
        raise HTTPException(409, "OTP_EXPIRED")
    if session.otp_attempts >= 3:
        raise HTTPException(429, "OTP_ATTEMPTS_EXHAUSTED")
    session.otp_attempts += 1
    result = verify_otp(request.code)

    if result.verified:
        session.otp_verified = True

        session.log_event(
            event_type="OTP_VERIFIED",
            outcome="SUCCESS",
        )

        session.move_to(CallState.VERIFIED)

        return {
            "verified": True,
            "state": session.state.value,
        }

    session.otp_verified = False

    session.log_event(
        event_type="OTP_FAILED",
        outcome="FAILED",
    )

    return {
        "verified": False,
        "state": session.state.value,
    }


@app.post("/search-loads")
@transactional
def search_loads_endpoint(
    request: SearchLoadsRequest,
    _: str | None = Depends(require_api_token),
) -> dict:
    session = get_session(request.call_id)

    if session is None:
        raise HTTPException(
            status_code=404,
            detail="SESSION_NOT_FOUND",
        )

    if session.state not in {
        CallState.VERIFIED,
        CallState.LOAD_SEARCH,
    }:
        raise HTTPException(
            status_code=409,
            detail=f"INVALID_STATE:{session.state.value}",
        )

    if not session.fmcsa_verified or not session.otp_verified:
        raise HTTPException(
            status_code=403,
            detail="VERIFICATION_REQUIRED",
        )

    if session.state == CallState.VERIFIED:
        session.move_to(CallState.LOAD_SEARCH)

    internal_loads = search_loads(
        origin=request.origin,
        destination=request.destination,
        equipment_type=request.equipment_type,
    )

    internal_loads = [item for item in internal_loads if not is_reserved(item.load.load_id)]
    session.offered_load_ids = [item.load.load_id for item in internal_loads]
    public_loads = [
        internal_load.load.model_dump(mode="json")
        for internal_load in internal_loads
    ]

    session.log_event(
        event_type="LOAD_SEARCH_COMPLETED",
        outcome="SUCCESS",
        metadata={
            "count": len(public_loads),
            "origin": request.origin,
            "destination": request.destination,
            "equipment_type": request.equipment_type,
        },
    )

    return {
        "count": len(public_loads),
        "loads": public_loads,
        "state": session.state.value,
    }

@app.post("/select-load")
@transactional
def select_load_endpoint(
    request: SelectLoadRequest,
    _: str | None = Depends(require_api_token),
) -> dict:
    session = get_session(request.call_id)

    if session is None:
        raise HTTPException(
            status_code=404,
            detail="SESSION_NOT_FOUND",
        )

    if session.state != CallState.LOAD_SEARCH:
        raise HTTPException(
            status_code=409,
            detail=f"INVALID_STATE:{session.state.value}",
        )

    if request.load_id not in session.offered_load_ids:
        raise HTTPException(409, "LOAD_NOT_OFFERED")
    if is_reserved(request.load_id):
        raise HTTPException(409, "LOAD_UNAVAILABLE")
    internal_load = get_load(request.load_id)

    if internal_load is None:
        return {
            "found": False,
            "load": None,
            "state": session.state.value,
        }

    session.selected_load_id = request.load_id

    session.log_event(
        event_type="LOAD_SELECTED",
        outcome="SUCCESS",
    )

    session.move_to(CallState.LOAD_PRESENTED)

    return {
        "found": True,
        "load": internal_load.load.model_dump(mode="json"),
        "state": session.state.value,
    }

@app.post("/negotiate-rate")
@transactional
def negotiate_rate_endpoint(
    request: NegotiateRateRequest,
    _: str | None = Depends(require_api_token),
) -> dict:
    session = get_session(request.call_id)

    if session is None:
        raise HTTPException(
            status_code=404,
            detail="SESSION_NOT_FOUND",
        )

    if session.state == CallState.LOAD_PRESENTED:
        if session.selected_load_id is None:
            raise HTTPException(
                status_code=409,
                detail="NO_SELECTED_LOAD",
            )

        internal_load = get_load(session.selected_load_id)

        if internal_load is None:
            raise HTTPException(
                status_code=404,
                detail="LOAD_NOT_FOUND",
            )

        session.current_broker_offer = Decimal(
            internal_load.load.loadboard_rate
        )
        session.negotiation_round = 0
        session.move_to(CallState.NEGOTIATING)

    elif session.state != CallState.NEGOTIATING:
        raise HTTPException(
            status_code=409,
            detail=f"INVALID_STATE:{session.state.value}",
        )

    internal_load = get_load(session.selected_load_id)

    if internal_load is None:
        raise HTTPException(
            status_code=404,
            detail="LOAD_NOT_FOUND",
        )

    decision = evaluate_carrier_offer(
        carrier_offer=request.carrier_offer,
        current_broker_offer=Decimal(
            str(session.current_broker_offer)
        ),
        max_rate=internal_load.max_rate,
        round_number=session.negotiation_round,
    )

    session.negotiation_round = decision.round_number

    if decision.decision == "ACCEPT":
        session.agreed_rate = request.carrier_offer

        session.log_event(
            event_type="NEGOTIATION_ACCEPTED",
            outcome="SUCCESS",
            metadata={
                "round_number": session.negotiation_round,
                "carrier_offer": str(request.carrier_offer),
            },
        )

        session.move_to(CallState.BOOKING)

    elif decision.decision == "COUNTER":
        session.current_broker_offer = Decimal(
            decision.offer_to_carrier
        )

        session.log_event(
            event_type="NEGOTIATION_COUNTER",
            outcome="SUCCESS",
            metadata={
                "round_number": session.negotiation_round,
                "offer_to_carrier": str(
                    decision.offer_to_carrier
                ),
            },
        )

    elif decision.decision == "FAILED_MAX_ROUNDS":
        session.log_event(
            event_type="NEGOTIATION_FAILED",
            outcome="FAILED",
            metadata={
                "round_number": session.negotiation_round,
            },
        )

        session.move_to(CallState.FAILED)

    return decision.model_dump(mode="json")


@app.post("/book-load")
@transactional
def book_load_endpoint(
    request: BookLoadRequest,
    _: str | None = Depends(require_api_token),
) -> dict:
    session = get_session(request.call_id)

    if session is None:
        raise HTTPException(
            status_code=404,
            detail="SESSION_NOT_FOUND",
        )
    if session.booking_completed:
        return {
            "success": True,
            "booking_id": session.booking_id,
            "load_id": session.selected_load_id,
            "agreed_rate": session.agreed_rate,
            "reason": "IDEMPOTENT_REPLAY",
            "state": session.state.value,
    }

    if session.state != CallState.BOOKING:
        raise HTTPException(
            status_code=409,
            detail=f"INVALID_STATE:{session.state.value}",
        )

    if not request.carrier_confirmed:
        return {
            "success": False,
            "reason": "EXPLICIT_CONFIRMATION_REQUIRED",
            "booking_id": None,
            "load_id": session.selected_load_id,
            "agreed_rate": session.agreed_rate,
        }

    if (
        session.selected_load_id is None
        or session.carrier_mc is None
        or session.agreed_rate is None
    ):
        raise HTTPException(
            status_code=409,
            detail="INCOMPLETE_SESSION_STATE",
        )

    if not session.fmcsa_verified or not session.otp_verified:
        raise HTTPException(403, "VERIFICATION_REQUIRED")
    if is_reserved(session.selected_load_id):
        raise HTTPException(409, "LOAD_UNAVAILABLE")
    result = book_load(
        load_id=session.selected_load_id,
        carrier_mc=session.carrier_mc,
        agreed_rate=session.agreed_rate,
    )

    if not result.success:
        session.log_event(
            event_type="BOOKING_FAILED",
            outcome="FAILED",
        )

        session.move_to(CallState.FAILED)

        return {
            **result.model_dump(mode="json"),
            "reason": "BOOKING_FAILED",
        }

    reserve(session.selected_load_id, session.call_id)
    session.booking_id = result.booking_id
    session.booking_completed = True

    session.log_event(
        event_type="BOOKING_CONFIRMED",
        outcome="SUCCESS",
        metadata={
            "booking_id": result.booking_id,
        },
    )

    

    session.move_to(CallState.HANDOFF)

    return {
        **result.model_dump(mode="json"),
        "reason": None,
        "state": session.state.value,
    }

@app.post("/handoff")
@transactional
def handoff_endpoint(
    request: HandoffRequest,
    _: str | None = Depends(require_api_token),
) -> dict:
    session = get_session(request.call_id)

    if session is None:
        raise HTTPException(
            status_code=404,
            detail="SESSION_NOT_FOUND",
        )

    if session.state != CallState.HANDOFF:
        raise HTTPException(
            status_code=409,
            detail=f"INVALID_STATE:{session.state.value}",
        )

    if (
        session.carrier_mc is None
        or session.selected_load_id is None
        or session.agreed_rate is None
    ):
        raise HTTPException(
            status_code=409,
            detail="INCOMPLETE_SESSION_STATE",
        )

    result = queue_for_senior_rep(
        carrier_mc=session.carrier_mc,
        load_id=session.selected_load_id,
        agreed_rate=session.agreed_rate,
    )

    session.log_event(
        event_type="HANDOFF_QUEUED",
        outcome="SUCCESS",
    )

    session.log_event(
        event_type="CALL_COMPLETED",
        outcome="SUCCESS",
    )

    session.move_to(CallState.COMPLETE)

    return {
        **result.model_dump(mode="json"),
        "state": session.state.value,
    }