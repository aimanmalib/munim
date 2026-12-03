# Security

Munim reads payment messages and drafts replies about money. Two properties matter most:

- every money action (credit extension, write-off, discount, credit note) is created as `pending` and only a human can approve it;
- every outgoing message carries a guard verdict (SIE guard model + policy check), and a message without a passing verdict is held.

If you find a way to apply a money action without approval, send a reply that skipped the guard, or make a reply reveal another
customer's balance, please open a private security advisory on this repository instead of a public issue.

The SIE key lives in `state/sie.env`, which git ignores. Never commit it.
