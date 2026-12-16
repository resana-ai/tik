"""Verifiable credentials without a vendor library: JOSE (ES256), SD-JWT VC, W3C Data Integrity
(``ecdsa-jcs-2019``), Bitstring Status Lists and ``did:web`` documents.

Everything is deterministic and unit-tested; keys are always passed in by the caller (the service
reads them from configuration, never from the repository).
"""
