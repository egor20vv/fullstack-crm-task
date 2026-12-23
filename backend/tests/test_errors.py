"""Error catalog and HTTP mapping."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from common.http.exception_handlers import register_exception_handlers
from common.http.status import http_status_for
from kernel.application.exception import ApplicationException, InfrastructureException
from kernel.domain.exception import DomainException
from kernel.errors import Error, Errors, GeneralErrors


class OrderErrors(Errors):
    """Sample bounded-context catalog."""

    CANNOT_CANCEL = Error(1, "Order cannot be cancelled")


def test_catalog_assigns_group() -> None:
    """Subclass name or GROUP_NAME becomes the error group."""
    assert GeneralErrors.NOT_FOUND.group == "general"
    assert GeneralErrors.NOT_FOUND.code == 1
    assert OrderErrors.CANNOT_CANCEL.group == "order"
    assert not hasattr(OrderErrors.CANNOT_CANCEL, "status_code")


def test_error_identity_ignores_message() -> None:
    """HTTP tables key by group and code, not by the message text."""
    assert Error(1, "Not found", group="general") == GeneralErrors.NOT_FOUND
    assert hash(Error(1, "other", group="general")) == hash(GeneralErrors.NOT_FOUND)


def test_exception_keeps_catalog_entry_and_cause() -> None:
    """Cause lives on the exception, the catalog entry stays intact."""
    exc = ApplicationException(GeneralErrors.NOT_FOUND, cause="order 1")
    assert exc.error is GeneralErrors.NOT_FOUND
    assert exc.error.group == "general"
    assert exc.cause == "order 1"
    assert "order 1" in str(exc)
    assert "HTTP/" not in str(exc)


def test_http_status_uses_general_defaults() -> None:
    """Shared application errors have explicit HTTP defaults in presentation."""
    assert http_status_for(ApplicationException(GeneralErrors.NOT_FOUND)) == 404
    assert http_status_for(ApplicationException(GeneralErrors.ALREADY_EXISTS)) == 409
    assert http_status_for(ApplicationException(GeneralErrors.VALIDATION_ERROR)) == 422


def test_http_status_defaults_by_layer() -> None:
    """Unmapped domain errors are 409, unmapped application errors are 400."""
    assert http_status_for(DomainException(OrderErrors.CANNOT_CANCEL)) == 409
    assert http_status_for(ApplicationException(OrderErrors.CANNOT_CANCEL)) == 400


def test_http_status_accepts_overrides() -> None:
    """A service can map its own catalog entries at the HTTP boundary."""
    status = http_status_for(
        DomainException(OrderErrors.CANNOT_CANCEL),
        extra={OrderErrors.CANNOT_CANCEL: 422},
    )
    assert status == 422


def test_domain_exception_json_and_status() -> None:
    """Domain exceptions use the shared envelope and the layer default status."""
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/cancel")
    async def cancel() -> None:
        raise DomainException(OrderErrors.CANNOT_CANCEL, cause="order 1")

    with TestClient(app) as test_client:
        response = test_client.get("/cancel")

    assert response.status_code == 409
    assert response.json() == {
        "error_group": "order",
        "error_code": 1,
        "message": "Order cannot be cancelled",
        "cause": "order 1",
    }


def test_application_not_found_is_404() -> None:
    """Use-case not-found is an application error with a known HTTP status."""
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/missing")
    async def missing() -> None:
        raise ApplicationException(GeneralErrors.NOT_FOUND, cause="order 1")

    with TestClient(app) as test_client:
        response = test_client.get("/missing")

    assert response.status_code == 404
    assert response.json()["cause"] == "order 1"


def test_infrastructure_exception_hides_details() -> None:
    """Adapter failures become a generic internal error for the client."""
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/down")
    async def down() -> None:
        raise InfrastructureException("postgres refused connection")

    with TestClient(app) as test_client:
        response = test_client.get("/down")

    assert response.status_code == 500
    assert response.json() == {
        "error_group": "general",
        "error_code": 0,
        "message": "Internal error",
        "cause": None,
    }


def test_http_status_override_on_handlers() -> None:
    """register_exception_handlers accepts a per-service status table."""
    app = FastAPI()
    register_exception_handlers(app, http_status={OrderErrors.CANNOT_CANCEL: 422})

    @app.get("/cancel")
    async def cancel() -> None:
        raise DomainException(OrderErrors.CANNOT_CANCEL)

    with TestClient(app) as test_client:
        response = test_client.get("/cancel")

    assert response.status_code == 422
