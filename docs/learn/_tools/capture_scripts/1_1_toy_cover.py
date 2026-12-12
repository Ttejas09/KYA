# Toy example (not our code): a signature protects only the parts it covers, and a careless
# cleaner can turn one payee id into another. Run it with the project's Python.
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

agent_key = Ed25519PrivateKey.generate()  # the agent keeps this secret
public = agent_key.public_key()  # the bank holds only this


def toy_base(method, host, path, amount):
    return f"{method}\n{host}\n{path}".encode()  # the amount is left out


def check(method, host, path, amount, signature):
    try:
        public.verify(signature, toy_base(method, host, path, amount))
    except InvalidSignature:
        return "bad_signature"
    return "verified"


def remove_every_space(upi_id):  # the careless cleaner
    return "".join(upi_id.split()).lower()


sig = agent_key.sign(toy_base("POST", "bank.example", "/bills/pay", 1840))
print("same request  :", check("POST", "bank.example", "/bills/pay", 1840, sig))
print("path changed  :", check("POST", "bank.example", "/transfer", 1840, sig))
print("host changed  :", check("POST", "attacker.example", "/bills/pay", 1840, sig))
print("amount changed:", check("POST", "bank.example", "/bills/pay", 99000, sig))
print(
    "two ids typed :", remove_every_space("ramesh k@okfake"), remove_every_space("rameshk@okfake")
)
