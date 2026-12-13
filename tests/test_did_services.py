"""A document that names the same service twice is asking the reader to guess.

DID Core, `service`: "Each service map MUST contain id, type, and serviceEndpoint". For
the id: "A conforming consumer MUST produce an error if it detects multiple service
entries with the same id". For the endpoint: "a string that conforms to the rules of
[RFC3986] for URIs, a map, or a set composed of a one or more strings that conform to
the rules of [RFC3986] for URIs and/or maps".

Measured before this round: nothing in this build read `service` at all. A document
listing `#msg` twice -- once at https://msg.example/, once at https://evil.example/ --
resolved without a word, and a service with no endpoint at all resolved too.
"""
import pytest

from uibc_core import did as D

SUBJECT = "did:web:alice.example"


def _doc(services):
    return {"id": SUBJECT, "service": services}


def _svc(sid="#msg", type="Messaging", endpoint="https://msg.example/"):
    entry = {"id": sid, "type": type}
    if endpoint is not None:
        entry["serviceEndpoint"] = endpoint
    return entry


def test_two_entries_under_one_id_are_refused_by_name():
    doc = _doc([_svc(endpoint="https://msg.example/"),
                _svc(endpoint="https://evil.example/")])
    with pytest.raises(D.DIDError) as err:
        D.services(doc)
    assert "#msg" in str(err.value)
    assert "evil.example" in str(err.value)


def test_a_relative_id_is_resolved_against_the_document():
    entries = D.services(_doc([_svc(sid="#msg")]))
    assert entries[0]["id"] == SUBJECT + "#msg"


def test_an_absolute_id_is_kept_as_written():
    entries = D.services(_doc([_svc(sid=SUBJECT + "#msg")]))
    assert entries[0]["id"] == SUBJECT + "#msg"


def test_the_same_id_in_two_spellings_is_one_entry_not_two():
    """`#msg` and `did:web:alice.example#msg` name the same service, so a document
    that writes both has produced a duplicate."""
    with pytest.raises(D.DIDError):
        D.services(_doc([_svc(sid="#msg", endpoint="https://a.example/"),
                         _svc(sid=SUBJECT + "#msg", endpoint="https://b.example/")]))


def test_a_service_with_no_endpoint_is_refused_by_name():
    with pytest.raises(D.DIDError) as err:
        D.services(_doc([_svc(endpoint=None)]))
    assert "serviceEndpoint" in str(err.value)


def test_a_service_with_no_type_is_refused_by_name():
    entry = _svc()
    entry.pop("type")
    with pytest.raises(D.DIDError) as err:
        D.services(_doc([entry]))
    assert "type" in str(err.value)


def test_an_endpoint_without_a_scheme_is_refused():
    with pytest.raises(D.DIDError) as err:
        D.services(_doc([_svc(endpoint="msg.example/inbox")]))
    assert "msg.example/inbox" in str(err.value)


def test_type_may_be_a_set():
    entries = D.services(_doc([_svc(type=["Messaging", "DIDCommMessaging"])]))
    assert entries[0]["type"] == ["Messaging", "DIDCommMessaging"]


def test_an_empty_type_set_is_refused():
    with pytest.raises(D.DIDError):
        D.services(_doc([_svc(type=[])]))


def test_a_type_entry_that_is_not_a_string_is_refused():
    with pytest.raises(D.DIDError):
        D.services(_doc([_svc(type=[42])]))


def test_an_endpoint_map_comes_back_as_a_map():
    endpoint = {"uri": "https://msg.example/", "accept": ["didcomm/v2"]}
    entries = D.services(_doc([_svc(endpoint=endpoint)]))
    assert entries[0]["serviceEndpoint"] == [endpoint]


def test_an_endpoint_set_is_flattened_in_document_order():
    endpoints = ["https://one.example/", {"uri": "https://two.example/"}]
    entries = D.services(_doc([_svc(endpoint=endpoints)]))
    assert entries[0]["serviceEndpoint"] == endpoints


def test_an_empty_endpoint_set_is_refused():
    with pytest.raises(D.DIDError):
        D.services(_doc([_svc(endpoint=[])]))


def test_a_single_map_instead_of_a_set_is_refused_with_its_reason():
    with pytest.raises(D.DIDError) as err:
        D.services({"id": SUBJECT, "service": _svc()})
    assert "array" in str(err.value)


def test_no_service_property_is_no_services_not_an_error():
    assert D.services({"id": SUBJECT}) == []


def test_the_filter_returns_only_the_type_asked_for():
    doc = _doc([_svc(type="Messaging"), _svc(sid="#domains", type="LinkedDomains",
                                             endpoint="https://alice.example/")])
    assert D.service_endpoints(doc, "LinkedDomains") == ["https://alice.example/"]
    assert D.service_endpoints(doc, "DIDCommMessaging") == []
    assert len(D.service_endpoints(doc)) == 2


def test_a_did_key_document_advertises_nothing():
    """Synthesised documents have no `service`, and the accessor says so quietly."""
    assert D.services(D.resolve("did:key:" + "z6Mkf5rGMoatrSj1f4CyvuHBeXJELe9RPdzo2PKGNCKVt1Bk")) \
        == []


def test_a_service_without_an_id_is_refused():
    entry = _svc()
    entry.pop("id")
    with pytest.raises(D.DIDError) as err:
        D.services(_doc([entry]))
    assert "id" in str(err.value)
