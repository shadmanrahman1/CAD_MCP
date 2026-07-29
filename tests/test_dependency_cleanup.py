from __future__ import annotations

from dataclasses import dataclass

from OpenCADBridge.dependency_cleanup import (
    CandidateReferenceLease,
    GraphPreparedStateChange,
    TargetReferenceLease,
)


class _Reference:
    def __init__(self) -> None:
        self.clear_count = 0

    def __call__(self) -> object | None:
        return None

    def clear(self) -> None:
        self.clear_count += 1


@dataclass
class _Handle:
    object_ref: _Reference
    provisional: bool


class _InnerChange:
    coordinator = object()
    base_state = object()
    next_state = object()

    def __init__(self) -> None:
        self.discard_count = 0
        self.release_count = 0

    def discard(self) -> None:
        self.discard_count += 1

    def release_after_commit(self) -> None:
        self.release_count += 1


def test_candidate_lease_clears_provisional_once_before_handoff() -> None:
    provisional = _Reference()
    existing = _Reference()
    lease = CandidateReferenceLease()
    lease.add(_Handle(provisional, True))
    lease.add(_Handle(provisional, True))
    lease.add(_Handle(existing, False))

    lease.clear_if_handles_owner()
    lease.clear_if_handles_owner()

    assert provisional.clear_count == 1
    assert existing.clear_count == 0
    assert not lease.handoff_to_batch()


def test_candidate_lease_delegates_without_clearing() -> None:
    provisional = _Reference()
    lease = CandidateReferenceLease()
    lease.add(_Handle(provisional, True))

    assert lease.handoff_to_batch()
    lease.clear_if_handles_owner()
    assert lease.complete_batch_handoff()
    lease.clear_if_delegated_owner()

    assert provisional.clear_count == 0
    assert not lease.handoff_to_batch()
    assert not lease.complete_batch_handoff()


def test_candidate_lease_clears_delegated_failure_once() -> None:
    provisional = _Reference()
    lease = CandidateReferenceLease()
    lease.add(_Handle(provisional, True))
    assert lease.handoff_to_batch()

    lease.clear_if_delegated_owner()
    lease.clear_if_delegated_owner()
    lease.clear_if_handles_owner()

    assert provisional.clear_count == 1
    assert not lease.complete_batch_handoff()


def test_inactive_graph_wrapper_does_not_touch_inner_or_references() -> None:
    target = _Reference()
    target_lease = TargetReferenceLease()
    target_lease.add(_Handle(target, True))
    inner = _InnerChange()
    wrapper = GraphPreparedStateChange(inner, target_lease)

    wrapper.discard()
    wrapper.release_after_commit()

    assert inner.discard_count == 0
    assert inner.release_count == 0
    assert target.clear_count == 0
    target_lease.clear_if_attempt_owner()
    assert target.clear_count == 1


def test_graph_discard_claims_inner_and_target_cleanup_exactly_once() -> None:
    target = _Reference()
    existing = _Reference()
    target_lease = TargetReferenceLease()
    target_lease.add(_Handle(target, True))
    target_lease.add(_Handle(target, True))
    target_lease.add(_Handle(existing, False))
    inner = _InnerChange()
    wrapper = GraphPreparedStateChange(inner, target_lease)
    assert target_lease.transfer_to_graph()

    wrapper.discard()
    wrapper.discard()
    wrapper.release_after_commit()
    target_lease.clear_if_attempt_owner()

    assert inner.discard_count == 1
    assert inner.release_count == 0
    assert target.clear_count == 1
    assert existing.clear_count == 0


def test_graph_release_prevents_later_discard() -> None:
    target = _Reference()
    target_lease = TargetReferenceLease()
    target_lease.add(_Handle(target, True))
    inner = _InnerChange()
    wrapper = GraphPreparedStateChange(inner, target_lease)
    assert target_lease.transfer_to_graph()

    wrapper.release_after_commit()
    wrapper.discard()
    wrapper.release_after_commit()

    assert inner.discard_count == 0
    assert inner.release_count == 1
    assert target.clear_count == 1


def test_wrapper_delegates_prepared_state_properties() -> None:
    inner = _InnerChange()
    wrapper = GraphPreparedStateChange(inner, TargetReferenceLease())

    assert wrapper.coordinator is inner.coordinator
    assert wrapper.base_state is inner.base_state
    assert wrapper.next_state is inner.next_state


def test_target_transfer_is_checked_and_one_way() -> None:
    target_lease = TargetReferenceLease()

    assert target_lease.transfer_to_graph()
    assert not target_lease.transfer_to_graph()
    assert target_lease.claim_graph_cleanup() == ()
    assert target_lease.claim_graph_cleanup() is None
