"""AC1 companion: every error response uses the uniform code/message/request_id envelope."""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def assert_error_envelope(response):
    assert response.headers['content-type'].startswith('application/json')
    body = response.json()
    for key in ('code', 'message', 'request_id'):
        assert key in body, 'missing %s in %s' % (key, body)
        assert isinstance(body[key], str) and body[key].strip(), 'empty %s' % key
    assert response.headers.get('x-request-id')


def test_not_found_uses_uniform_envelope():
    response = client.get('/crm/_errors/not-found')
    assert response.status_code == 404
    assert_error_envelope(response)
    assert response.json()['code'] == 'user_not_found'


def test_validation_error_uses_uniform_envelope():
    response = client.post('/crm/users')  # missing required 'name' query parameter
    assert response.status_code == 422
    assert_error_envelope(response)
    assert response.json()['code'] == 'invalid_request'


def test_invalid_uuid_path_uses_uniform_envelope():
    response = client.get('/finance/invoices/not-a-uuid')
    assert response.status_code == 422
    assert_error_envelope(response)


def test_success_carries_request_id_header():
    response = client.get('/crm/users')
    assert response.status_code == 200
    rid = response.headers.get('x-request-id')
    assert rid and str(uuid.UUID(rid))
