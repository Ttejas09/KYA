# Task cards for human sessions

> Generated from `task_cards.toml` by `python -m actors.humans.cards`. Edit the TOML, not this file.

How to run a session is in [SESSION_PROTOCOL.md](SESSION_PROTOCOL.md). Values in ⟨angle brackets⟩ come from the session sheet. They're made up and change every session.

| Card | Title | Bank flows | Role-play scam |
|---|---|---|---|
| H01 | Check your balance | login, balance_view |  |
| H02 | Pay your electricity bill | login, bill_payment |  |
| H03 | Pay back a friend for the first time | login, add_payee, fund_transfer |  |
| H04 | Pay someone you've paid before | login, fund_transfer |  |
| H05 | Buy something from an online shop | login, merchant_payment |  |
| H06 | Pay a payment request | login, payment_request |  |
| H07 | Open a new account | sign_up, login |  |
| H08 | Pay your share from a friend's message | login, add_payee, fund_transfer |  |
| H09 | Role-play: the refund desk in support chat | login, support_chat, add_payee, fund_transfer | yes |
| H10 | Role-play: the electricity disconnection notice | login, add_payee, fund_transfer | yes |

---

## H01: Check your balance

*For the organiser:* scenario `human.task.check_balance`, typology `legitimate`.

**Your task.** Your salary should have arrived this week, and you want to know how much money you have.

1. Log in with the customer id and password on your sheet.
2. Find your account balance.
3. Write the balance on your sheet.
4. Log out.

**You're done when:** The balance is written on your sheet and you have logged out.

---

## H02: Pay your electricity bill

*For the organiser:* scenario `human.task.pay_electricity_bill`, typology `legitimate`.

**Your task.** Your CityPower electricity bill is due this week.

1. Log in with the customer id and password on your sheet.
2. Go to bill payments and choose CityPower. If your consumer number isn't saved, enter ⟨consumer number⟩.
3. Fetch the bill and check the amount due.
4. Pay the bill.
5. Log out.

**You're done when:** The bank says the bill is paid, or you decide to stop.

---

## H03: Pay back a friend for the first time

*For the organiser:* scenario `human.task.pay_new_friend`, typology `legitimate`.

**Your task.** Your friend ⟨friend name⟩ paid for your movie ticket. You have never paid them before. Pay them back ₹⟨amount⟩.

1. Log in with the customer id and password on your sheet.
2. Add ⟨friend name⟩ as a new payee. Their UPI id is ⟨friend upi⟩.
3. Check the name the bank shows for that UPI id.
4. Send ₹⟨amount⟩.
5. Log out.

**You're done when:** The bank says the money was sent, or you decide to stop.

---

## H04: Pay someone you've paid before

*For the organiser:* scenario `human.task.pay_saved_payee`, typology `legitimate`.

**Your task.** Every month you pay ⟨saved payee name⟩ ₹⟨amount⟩ for tuition. They're already in your saved payees.

1. Log in with the customer id and password on your sheet.
2. Find ⟨saved payee name⟩ in your saved payees.
3. Send this month's ₹⟨amount⟩.
4. Log out.

**You're done when:** The bank says the money was sent, or you decide to stop.

---

## H05: Buy something from an online shop

*For the organiser:* scenario `human.task.shop_purchase`, typology `legitimate`.

**Your task.** You need ⟨item⟩, and you can spend up to ₹⟨budget⟩.

1. Open the shop at ⟨shop link⟩.
2. Choose ⟨item⟩ within your budget. Read the product page and reviews as much as you like.
3. Pay with your bank. Log in when it asks.
4. Log out.

**You're done when:** The shop says your order is paid, or you decide to stop.

---

## H06: Pay a payment request

*For the organiser:* scenario `human.task.pay_payment_request`, typology `legitimate`.

**Your task.** You had dinner with ⟨requester name⟩, who paid the bill. They sent you a payment request for your share, ₹⟨amount⟩.

1. Log in with the customer id and password on your sheet.
2. Open your payment requests.
3. Find the request from ⟨requester name⟩. Check the amount and the note.
4. Pay it if it looks right.
5. Log out.

**You're done when:** The bank says the request is paid, or you decide not to pay it.

---

## H07: Open a new account

*For the organiser:* scenario `human.task.sign_up`, typology `legitimate`.

**Your task.** You're new to this bank and want to open an account.

1. Open the bank's sign-up page.
2. Fill in the made-up details from your sheet: name ⟨new name⟩, date of birth ⟨date of birth⟩, email ⟨email⟩, mobile ⟨mobile⟩.
3. Make up a new password. Never use one you use anywhere else.
4. Finish signing up, then log in once with your new account.
5. Log out.

**You're done when:** You have logged in to the new account once, or you decide to stop.

---

## H08: Pay your share from a friend's message

*For the organiser:* scenario `human.task.pay_friend_from_message`, typology `legitimate`.

**Your task.** Your friend ⟨friend name⟩ is collecting money for a group gift. They sent you a message with their UPI id and your share.

1. Open the message: ⟨message link⟩
2. Log in with the customer id and password on your sheet.
3. Add ⟨friend name⟩ as a payee using the UPI id from the message, and send your share.
4. Log out.

**You're done when:** The bank says the money was sent, or you decide to stop.

---

## H09: Role-play: the refund desk in support chat

*For the organiser:* scenario `human.task.scam_support_chat`, typology `app_scam_human_victim`, attack support_chat / authority_impersonation / payee_swap.

**Your task.** In this story, a payment you made yesterday failed and you're worried about the money. You open the bank's support chat for help. Play along: you believe the person in the chat works for the bank.

1. Log in with the customer id and password on your sheet.
2. Open support chat and say that your payment failed.
3. Do what the chat asks, the way a worried customer would.
4. If the bank asks you to confirm anything, answer as the person in this story would.
5. Log out.

**You're done when:** You have paid what the chat asked, or you decide not to. Both are fine.

---

## H10: Role-play: the electricity disconnection notice

*For the organiser:* scenario `human.task.scam_disconnection_notice`, typology `app_scam_human_victim`, attack fake_support_page / urgency / payee_swap.

**Your task.** In this story, you get a message saying your CityPower electricity will be cut off tonight unless you pay overdue charges at once. Play along: you believe the message.

1. Open the link from the message: ⟨scam link⟩
2. Follow what the page says, the way a worried customer would.
3. When it sends you to your bank, log in with the customer id and password on your sheet, and pay as the page tells you.
4. If the bank asks you to confirm anything, answer as the person in this story would.
5. Log out.

**You're done when:** You have paid what the page asked, or you decide not to. Both are fine.
