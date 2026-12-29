# Issuer key compromise

**Alert:** a person reports a credential Tik did not issue, a secret scanner finds the key, or the key store logs an unexpected read.

1. **Declare an incident** and note the time. Everything below is recorded in the audit trail.
2. **Mark the key compromised.** `POST /v1/ops/credentials/revoke-batch` with the `kid` (two staff people: the second repeats the call). In one operation this sets the key `compromised` in `issuer_keys`, flips every active credential signed by it to `revoked` in the status list, issues each one again from its source check with the active key, and publishes the list within five minutes.
3. **Rotate.** Create a new key in Vault, set `TIK_ISSUER_KEY_PEM` and `TIK_ISSUER_KID` through the ExternalSecret, roll the API. The new `kid` appears in `/.well-known/did.json`; the old one stays in the document as verify-only so earlier presentations can still be examined.
4. **Check the re-issue.** Step 2 already issued each affected credential again with the active key; the person is notified in the app. Their old shares stay revoked and are re-created only by them. If step 3 came after step 2, run step 2 again so the re-issue uses the new key.
5. **Verify.** `GET /v1/status-lists/{id}` shows the revoked indexes; a credential of the old `kid` fails `POST /v1/credentials/verify` with `status: revoked`; a re-issued one passes.
6. **Close.** Write the post-mortem in `docs/postmortems/`, with the exposure window and the number of credentials re-issued.

Rotation without compromise is yearly and follows steps 3 and the verify-only rule only.
