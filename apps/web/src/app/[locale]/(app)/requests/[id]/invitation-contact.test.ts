import { expect, it } from "vitest";
import { invitationContact } from "./invitation-contact";

const phone = "0912•••4567";
const email = "a•••@example.test";

it.each([
  { channels: ["email"], masked: email },
  { channels: ["sms"], masked: phone },
  { channels: ["sms", "sms"], masked: phone },
])("shows the matching masked recipient for $channels", ({ channels, masked }) => {
  expect(invitationContact(channels, masked)).toEqual({ kind: "contact", masked });
});

it.each([
  { channels: ["email"], masked: phone, kind: "email" },
  { channels: ["sms"], masked: email, kind: "sms" },
  { channels: ["email", "sms"], masked: phone, kind: "both" },
  { channels: ["email"], masked: "ignored@example.test", kind: "email" },
  { channels: ["sms"], masked: null, kind: "sms" },
  { channels: ["other"], masked: phone, kind: "unknown" },
  { channels: [], masked: phone, kind: "unknown" },
  { channels: undefined, masked: email, kind: "unknown" },
])("omits contact details for mismatched or unavailable recipients ($channels)", ({ channels, masked, kind }) => {
  expect(invitationContact(channels, masked)).toEqual({ kind });
});
