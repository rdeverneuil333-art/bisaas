"""Outbound dial outcome from an Amazon Connect contact record (Rob's decision, 2026-12-02).

No Answer is split into its causes, and calls that were never placed are not dials:

- answered: the customer endpoint answered (ConnectedToSystemTimestamp), or AMD
  reported HUMAN_ANSWERED.
- voicemail: AMD reported VOICEMAIL_BEEP or VOICEMAIL_NO_BEEP.
- no_answer: the call rang out. DisconnectReason TELECOM_UNANSWERED or TELECOM_TIMEOUT,
  AMD_UNANSWERED, or TELECOM_ORIGINATOR_CANCEL (for outbound calls AWS sends this cancel
  after about 60 s unanswered; it also covers an agent or API cancel before connecting,
  which the record does not tell apart). An unanswered call with no DisconnectReason is
  also counted here.
- busy: TELECOM_BUSY or AMD SIT_TONE_BUSY.
- invalid_number: TELECOM_NUMBER_INVALID or AMD SIT_TONE_INVALID_NUMBER.
- network_failure: TELECOM_PROBLEM (destination network problem), TELECOM_POTENTIAL_BLOCKING
  (possible spam or reputation blocking by the destination carrier) or AMD SIT_TONE_DETECTED
  (a special information tone other than busy or invalid number).
- not_dialled: the call was never placed. EXPIRED (not enough agents or telecom capacity),
  OUTBOUND_DESTINATION_ENDPOINT_ERROR, OUTBOUND_RESOURCE_ERROR, OUTBOUND_ATTEMPT_FAILED,
  OUTBOUND_PREVIEW_DISCARDED and DISCARDED. These are not dials or attempts, so they are left
  out of dials, attempts, Penetration and Saturation.
- other: placed but ended unanswered for any other reason (for example
  FAX_MACHINE_DETECTED, or a DisconnectReason not listed above). A dial, not a contact.

AWS sources: contact record data model (DisconnectReason, AnsweringMachineDetectionStatus)
and the Amazon Connect routing troubleshooting guide for the TELECOM_* reasons.
"""

from __future__ import annotations

from typing import Optional

ANSWERED = "answered"
VOICEMAIL = "voicemail"
NO_ANSWER = "no_answer"
BUSY = "busy"
INVALID_NUMBER = "invalid_number"
NETWORK_FAILURE = "network_failure"
NOT_DIALLED = "not_dialled"
OTHER = "other"

DIAL_OUTCOMES = (ANSWERED, VOICEMAIL, NO_ANSWER, BUSY, INVALID_NUMBER, NETWORK_FAILURE, OTHER, NOT_DIALLED)
# Outcomes where nobody (person or machine) took the call.
UNANSWERED_OUTCOMES = frozenset({NO_ANSWER, BUSY, INVALID_NUMBER, NETWORK_FAILURE, OTHER, NOT_DIALLED})

NOT_DIALLED_REASONS = frozenset(
    {
        "EXPIRED",
        "OUTBOUND_DESTINATION_ENDPOINT_ERROR",
        "OUTBOUND_RESOURCE_ERROR",
        "OUTBOUND_ATTEMPT_FAILED",
        "OUTBOUND_PREVIEW_DISCARDED",
        "DISCARDED",
    }
)
REASON_OUTCOMES = {
    "TELECOM_UNANSWERED": NO_ANSWER,
    "TELECOM_TIMEOUT": NO_ANSWER,
    "TELECOM_ORIGINATOR_CANCEL": NO_ANSWER,
    "TELECOM_BUSY": BUSY,
    "TELECOM_NUMBER_INVALID": INVALID_NUMBER,
    "TELECOM_PROBLEM": NETWORK_FAILURE,
    "TELECOM_POTENTIAL_BLOCKING": NETWORK_FAILURE,
}
AMD_OUTCOMES = {
    "HUMAN_ANSWERED": ANSWERED,
    "VOICEMAIL_BEEP": VOICEMAIL,
    "VOICEMAIL_NO_BEEP": VOICEMAIL,
    "AMD_UNANSWERED": NO_ANSWER,
    "SIT_TONE_BUSY": BUSY,
    "SIT_TONE_INVALID_NUMBER": INVALID_NUMBER,
    "SIT_TONE_DETECTED": NETWORK_FAILURE,
    "FAX_MACHINE_DETECTED": OTHER,
}
# AMD_UNRESOLVED, AMD_UNRESOLVED_SILENCE, AMD_NOT_APPLICABLE and AMD_ERROR say nothing about
# the outcome: the connect timestamp and DisconnectReason decide.


def classify_dial_outcome(
    connected: bool,
    disconnect_reason: Optional[str],
    amd_status: Optional[str] = None,
) -> str:
    reason = (disconnect_reason or "").strip().upper()
    amd = (amd_status or "").strip().upper()
    if reason in NOT_DIALLED_REASONS:
        return NOT_DIALLED
    if amd in AMD_OUTCOMES:
        return AMD_OUTCOMES[amd]
    if connected:
        return ANSWERED
    if not reason:
        return NO_ANSWER
    return REASON_OUTCOMES.get(reason, OTHER)
