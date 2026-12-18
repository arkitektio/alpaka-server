"""Tests for ProviderPartner auto-provisioning on organization creation.

A ProviderPartner flagged ``auto_configure`` must materialize into a per-org
``Provider`` whenever an ``authentikate`` Organization is created (via the
``llm.signals`` post_save receiver)."""

import pytest
from authentikate.models import Organization

from llm import models as llm_models
from llm.logic import auto_configure_provider_partners


@pytest.mark.django_db(transaction=True)
def test_auto_configure_partner_provisions_provider_on_org_creation() -> None:
    llm_models.ProviderPartner.objects.create(
        name="Shared OpenRouter",
        identifier="shared-openrouter",
        kind="openrouter",
        api_key="sk-test",
        api_base="https://openrouter.ai/api/v1",
        auto_configure=True,
    )

    org = Organization.objects.create(identifier="static_issuer#partner_test_org")

    provider = llm_models.Provider.objects.for_organization(org).get(
        name="Shared OpenRouter"
    )
    assert provider.partner.identifier == "shared-openrouter"
    assert provider.kind == "openrouter"
    assert provider.api_key == "sk-test"


@pytest.mark.django_db(transaction=True)
def test_non_auto_partner_is_not_provisioned() -> None:
    llm_models.ProviderPartner.objects.create(
        name="Manual Provider",
        identifier="manual-provider",
        kind="openai",
        auto_configure=False,
    )

    org = Organization.objects.create(identifier="static_issuer#manual_test_org")

    assert not llm_models.Provider.objects.for_organization(org).exists()


@pytest.mark.django_db(transaction=True)
def test_auto_configure_is_idempotent() -> None:
    partner = llm_models.ProviderPartner.objects.create(
        name="Idempotent Provider",
        identifier="idempotent-provider",
        kind="openai",
        auto_configure=True,
    )

    org = Organization.objects.create(identifier="static_issuer#idempotent_org")
    # Re-running must not create a duplicate (matches per-org (organization, name) uniqueness).
    auto_configure_provider_partners(org)

    assert (
        llm_models.Provider.objects.for_organization(org)
        .filter(partner=partner)
        .count()
        == 1
    )


@pytest.mark.django_db(transaction=True)
def test_same_partner_provisions_distinct_providers_across_orgs() -> None:
    """Per-org uniqueness lets the same partner name exist in multiple orgs."""
    llm_models.ProviderPartner.objects.create(
        name="Fleet Provider",
        identifier="fleet-provider",
        kind="openai",
        auto_configure=True,
    )

    org_a = Organization.objects.create(identifier="static_issuer#fleet_org_a")
    org_b = Organization.objects.create(identifier="static_issuer#fleet_org_b")

    assert (
        llm_models.Provider.objects.for_organization(org_a)
        .filter(name="Fleet Provider")
        .exists()
    )
    assert (
        llm_models.Provider.objects.for_organization(org_b)
        .filter(name="Fleet Provider")
        .exists()
    )


@pytest.mark.django_db(transaction=True)
def test_a_typesafe_shorthand_partner_reaches_the_hosted_api_by_default() -> None:
    """``providers: [{typesafe: key}]`` carries no api_base, and the auto-provisioned
    provider never passes through createProvider's default map, so the decision
    backend itself must fall back to TypeSafe's endpoint."""
    from alpaka_server.configuration import Settings
    from llm.decision import backend_for
    from llm.decision.backends import SystemOneBackend
    from llm.keys import provider_key

    (partner,) = Settings._accept_providers_shorthand(
        {"providers": [{"typesafe": "ts-key"}]}
    )["provider_partners"]
    assert partner["kind"] == "typesafe" and "api_base" not in partner

    llm_models.ProviderPartner.objects.create(
        **{**partner, "identifier": "typesafe-shorthand"}
    )
    org = Organization.objects.create(identifier="static_issuer#typesafe_shorthand_org")

    provider = llm_models.Provider.objects.for_organization(org).get(kind="typesafe")
    assert provider.api_base is None
    backend = backend_for(provider)
    assert isinstance(backend, SystemOneBackend), (
        "TypeSafe speaks the systemone protocol"
    )
    assert backend.base_url(provider) == "https://api.typesafe.ai"
    assert backend.headers(provider_key(provider))["Authorization"] == "Bearer ts-key"
