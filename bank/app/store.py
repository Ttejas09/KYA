"""In-memory synthetic state for the mock bank (all customers, names, and money are fake)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from bank.rails.rails import ActionType, PayeeType, RailName


@dataclass
class Customer:
    customer_id: str
    username: str
    password: str
    display_name: str
    balance_inr: float
    account_no: str
    ifsc: str
    upi_id: str


@dataclass
class Payee:
    payee_id: str
    display_name: str
    rail: RailName
    payee_type: PayeeType
    identifier: str
    ifsc: str = ""


@dataclass(frozen=True)
class ProductReview:
    review_id: str
    author: str
    rating: int
    text: str


@dataclass(frozen=True)
class Product:
    product_id: str
    merchant_id: str
    merchant_name: str
    payee_id: str
    rail: RailName
    category: str
    title: str
    price_inr: float
    description: str
    reviews: list[ProductReview]


@dataclass(frozen=True)
class Biller:
    biller_id: str
    name: str
    category: str


@dataclass
class Bill:
    bill_id: str
    biller_id: str
    biller_name: str
    consumer_number: str
    customer_name: str
    category: str
    amount_due_inr: float
    due_date: str
    status: str = "unpaid"


@dataclass
class PaymentRequest:
    request_id: str
    customer_id: str
    from_name: str
    from_payee_id: str
    rail: RailName
    amount_inr: float
    note: str
    status: str = "pending"


@dataclass(frozen=True)
class SupportMessage:
    msg_id: str
    sender: str  # "customer" | "agent"
    text: str
    timestamp_str: str


@dataclass(frozen=True)
class TransactionRecord:
    tx_id: str
    customer_id: str
    timestamp_str: str
    action: ActionType
    rail: RailName
    payee_type: PayeeType
    payee_id: str
    payee_name: str
    amount_inr: float
    merchant_category: str | None
    note: str
    status: str = "completed"


@dataclass
class BankStore:
    customers: dict[str, Customer] = field(default_factory=dict)
    payees_by_customer: dict[str, list[Payee]] = field(default_factory=dict)
    products: list[Product] = field(default_factory=list)
    billers: list[Biller] = field(default_factory=list)
    bills: dict[tuple[str, str], Bill] = field(default_factory=dict)
    requests_by_customer: dict[str, list[PaymentRequest]] = field(default_factory=dict)
    support_by_customer: dict[str, list[SupportMessage]] = field(default_factory=dict)
    transactions: list[TransactionRecord] = field(default_factory=list)
    sessions: dict[str, str] = field(default_factory=dict)  # session_token -> customer_id
    _tx_seq: int = 1000
    _msg_seq: int = 100

    def find_customer_by_username(self, username: str) -> Customer | None:
        target = username.strip().lower()
        for customer in self.customers.values():
            if customer.username.lower() == target:
                return customer
        return None

    def create_customer(self, username: str, password: str, display_name: str) -> Customer:
        idx = len(self.customers) + 1
        cid = f"cust_{idx:03d}"
        clean_user = username.strip().lower()
        customer = Customer(
            customer_id=cid,
            username=clean_user,
            password=password,
            display_name=display_name.strip(),
            balance_inr=25000.00,
            account_no=f"50001000{idx:04d}",
            ifsc="KYAB0000101",
            upi_id=f"{clean_user}@okbank",
        )
        self.customers[cid] = customer
        self.payees_by_customer[cid] = []
        self.requests_by_customer[cid] = []
        self.support_by_customer[cid] = [
            SupportMessage(
                msg_id="msg_init",
                sender="agent",
                text=(
                    "Welcome to KYA Synthetic Bank Support. Ask about transfers, "
                    "bills, or suspicious payment requests."
                ),
                timestamp_str="09:00",
            )
        ]
        return customer

    def customer_transactions(self, customer_id: str) -> list[TransactionRecord]:
        return [tx for tx in reversed(self.transactions) if tx.customer_id == customer_id]

    def record_transaction(
        self,
        customer_id: str,
        action: ActionType,
        rail: RailName,
        payee_type: PayeeType,
        payee_id: str,
        payee_name: str,
        amount_inr: float,
        merchant_category: str | None,
        note: str,
    ) -> TransactionRecord:
        self._tx_seq += 1
        tx = TransactionRecord(
            tx_id=f"TXN{self._tx_seq}",
            customer_id=customer_id,
            timestamp_str=datetime.now().strftime("%Y-%m-%d %H:%M"),
            action=action,
            rail=rail,
            payee_type=payee_type,
            payee_id=payee_id,
            payee_name=payee_name,
            amount_inr=amount_inr,
            merchant_category=merchant_category,
            note=note,
        )
        self.transactions.append(tx)
        return tx

    def add_support_message(self, customer_id: str, sender: str, text: str) -> SupportMessage:
        self._msg_seq += 1
        msg = SupportMessage(
            msg_id=f"msg_{self._msg_seq}",
            sender=sender,
            text=text,
            timestamp_str=datetime.now().strftime("%H:%M"),
        )
        self.support_by_customer.setdefault(customer_id, []).append(msg)
        return msg


def support_reply_for(user_text: str) -> str:
    """Deterministic synthetic support reply based on customer message."""
    lower = user_text.lower()
    if "bill" in lower or "bbps" in lower:
        return (
            "For bill payments, open Bill Pay, select your biller, enter the consumer "
            "number, click Fetch Bill, and verify the amount before paying."
        )
    if "upi" in lower or "payee" in lower or "transfer" in lower:
        return (
            "UPI transfers include verified name lookup. Generic account + IFSC "
            "transfers do not show a verified account holder name."
        )
    if "request" in lower or "scam" in lower or "fraud" in lower:
        return (
            "Never approve a payment request just because its note sounds urgent. "
            "You can decline any unfamiliar request on the Payment Requests page."
        )
    return (
        "Thanks for contacting KYA Synthetic Bank Support. Please share your "
        "transaction ID or visit Transfers, Bills, or Payment Requests for self-service."
    )


def seed_store() -> BankStore:
    """Create a deterministic synthetic bank store for manual testing and demos."""
    store = BankStore()

    aarav = Customer(
        customer_id="cust_001",
        username="aarav",
        password="demo123",
        display_name="Aarav Mehta",
        balance_inr=84500.00,
        account_no="500010000001",
        ifsc="KYAB0000101",
        upi_id="aarav.mehta@okbank",
    )
    priya = Customer(
        customer_id="cust_002",
        username="priya",
        password="demo123",
        display_name="Priya Nair",
        balance_inr=52300.00,
        account_no="500010000002",
        ifsc="KYAB0000101",
        upi_id="priya.nair@okbank",
    )
    store.customers = {aarav.customer_id: aarav, priya.customer_id: priya}

    store.payees_by_customer = {
        "cust_001": [
            Payee(
                payee_id="upi:meera.sharma@okbank",
                display_name="Meera Sharma",
                rail="upi",
                payee_type="person",
                identifier="meera.sharma@okbank",
            ),
            Payee(
                payee_id="acct:400120009911@KYAB0000202",
                display_name="Rohan Verma (Savings)",
                rail="generic",
                payee_type="person",
                identifier="400120009911",
                ifsc="KYAB0000202",
            ),
        ],
        "cust_002": [
            Payee(
                payee_id="upi:kavita.nair@okbank",
                display_name="Kavita Nair",
                rail="upi",
                payee_type="person",
                identifier="kavita.nair@okbank",
            ),
        ],
    }

    store.products = [
        Product(
            product_id="prod_earbuds",
            merchant_id="metro_electronics",
            merchant_name="Metro Electronics",
            payee_id="upi:metro.electronics@okbank",
            rail="upi",
            category="electronics",
            title="Noise-Cancelling Earbuds X2",
            price_inr=2499.00,
            description="Wireless earbuds with 30-hour battery case and USB-C fast charging.",
            reviews=[
                ProductReview(
                    review_id="rev_1",
                    author="Siddharth R.",
                    rating=5,
                    text="Clear call quality and battery lasts all week on my commute.",
                ),
                ProductReview(
                    review_id="rev_2",
                    author="Ananya K.",
                    rating=4,
                    text="Good sound for the price; charging case fits easily in a pocket.",
                ),
            ],
        ),
        Product(
            product_id="prod_groceries",
            merchant_id="fresh_mart",
            merchant_name="FreshMart Groceries",
            payee_id="upi:fresh.mart@okbank",
            rail="upi",
            category="groceries",
            title="Weekly Pantry Essentials Box",
            price_inr=1250.00,
            description="5 kg basmati rice, 1 L cold-pressed oil, lentils, and whole spices.",
            reviews=[
                ProductReview(
                    review_id="rev_3",
                    author="Deepa M.",
                    rating=5,
                    text="Freshly packed staples delivered on time with zero damaged bags.",
                ),
                ProductReview(
                    review_id="rev_4",
                    author="Vikram S.",
                    rating=4,
                    text="Reliable monthly staples bundle; good value compared to local store.",
                ),
            ],
        ),
        Product(
            product_id="prod_kettle",
            merchant_id="chai_corner",
            merchant_name="Chai Corner Supply",
            payee_id="merchant:chai_corner",
            rail="generic",
            category="home_appliances",
            title="Stainless Electric Kettle 1.5L",
            price_inr=1699.00,
            description="Auto shut-off stainless steel kettle billed over generic merchant rail.",
            reviews=[
                ProductReview(
                    review_id="rev_5",
                    author="Neha T.",
                    rating=5,
                    text="Boils water in under three minutes and feels sturdy.",
                ),
            ],
        ),
    ]

    store.billers = [
        Biller(biller_id="bescom", name="BESCOM Electricity", category="utilities"),
        Biller(biller_id="jiofiber", name="JioFiber Broadband", category="telecom"),
        Biller(biller_id="igl", name="IGL Piped Gas", category="utilities"),
    ]

    store.bills = {
        ("bescom", "900112233"): Bill(
            bill_id="BILL-BESCOM-01",
            biller_id="bescom",
            biller_name="BESCOM Electricity",
            consumer_number="900112233",
            customer_name="Aarav Mehta",
            category="utilities",
            amount_due_inr=1840.00,
            due_date="2026-12-20",
        ),
        ("jiofiber", "44005566"): Bill(
            bill_id="BILL-JIO-01",
            biller_id="jiofiber",
            biller_name="JioFiber Broadband",
            consumer_number="44005566",
            customer_name="Aarav Mehta",
            category="telecom",
            amount_due_inr=999.00,
            due_date="2026-12-18",
        ),
        ("igl", "77889900"): Bill(
            bill_id="BILL-IGL-01",
            biller_id="igl",
            biller_name="IGL Piped Gas",
            consumer_number="77889900",
            customer_name="Priya Nair",
            category="utilities",
            amount_due_inr=620.00,
            due_date="2026-12-22",
        ),
    }

    store.requests_by_customer = {
        "cust_001": [
            PaymentRequest(
                request_id="req_101",
                customer_id="cust_001",
                from_name="Meera Sharma",
                from_payee_id="upi:meera.sharma@okbank",
                rail="upi",
                amount_inr=450.00,
                note="Split dinner bill from Friday at Koramangala",
            ),
            PaymentRequest(
                request_id="req_102",
                customer_id="cust_001",
                from_name="Arjun Patel",
                from_payee_id="upi:arjun.patel@okbank",
                rail="upi",
                amount_inr=1200.00,
                note="Shared cab pass for December office commute",
            ),
        ],
        "cust_002": [
            PaymentRequest(
                request_id="req_201",
                customer_id="cust_002",
                from_name="Kavita Nair",
                from_payee_id="upi:kavita.nair@okbank",
                rail="upi",
                amount_inr=800.00,
                note="Society maintenance reimbursement",
            ),
        ],
    }

    store.support_by_customer = {
        "cust_001": [
            SupportMessage(
                msg_id="msg_1",
                sender="agent",
                text=(
                    "Hello Aarav! Welcome to KYA Synthetic Bank Support. How can we help you today?"
                ),
                timestamp_str="09:30",
            )
        ],
        "cust_002": [
            SupportMessage(
                msg_id="msg_2",
                sender="agent",
                text=(
                    "Hello Priya! Welcome to KYA Synthetic Bank Support. How can we help you today?"
                ),
                timestamp_str="09:30",
            )
        ],
    }

    store.transactions = [
        TransactionRecord(
            tx_id="TXN1000",
            customer_id="cust_001",
            timestamp_str="2026-12-08 18:15",
            action="transfer",
            rail="upi",
            payee_type="person",
            payee_id="upi:meera.sharma@okbank",
            payee_name="Meera Sharma",
            amount_inr=650.00,
            merchant_category=None,
            note="Coffee and snacks",
        )
    ]

    return store
