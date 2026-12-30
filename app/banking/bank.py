from __future__ import annotations

import copy
import uuid

_OTP = "482916"
_ACCOUNTS = {
    "1234567890": {"holder": "Rahim Uddin", "balance": 45250.75, "status": "active",
                   "card_last4": "4521", "card_status": "active"},
    "2233445566": {"holder": "Fatema Begum", "balance": 120000.00, "status": "active",
                   "card_last4": "7788", "card_status": "blocked"},
    "9988776655": {"holder": "Tanvir Ahmed", "balance": 3410.00, "status": "dormant",
                   "card_last4": "1093", "card_status": "active"},
}


class BankAPI:
    def __init__(self):
        self._accounts = copy.deepcopy(_ACCOUNTS)

    def verify_customer(self, account_id: str, otp: str) -> dict:
        return {"verified": account_id in self._accounts and otp == _OTP}

    def get_account_balance(self, account_id: str) -> dict:
        account = self._accounts[account_id]
        return {"account_id": account_id, "currency": "BDT",
                "available_balance": account["balance"], "status": account["status"]}

    def get_card_status(self, account_id: str) -> dict:
        account = self._accounts[account_id]
        return {"card_last4": account["card_last4"], "status": account["card_status"]}

    def block_card(self, account_id: str, reason: str) -> dict:
        self._accounts[account_id]["card_status"] = "blocked"
        return {"success": True, "reference": f"BLK-{uuid.uuid4().hex[:8].upper()}"}
