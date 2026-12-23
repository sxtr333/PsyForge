"""Deterministic synthetic objects pairs for offline lab tests."""

from __future__ import annotations

import hashlib

from psyforge.lab.objects import (
    ObjectsBranchOutcome,
    ObjectsPair,
    cube_xyz_in_zone,
    make_final_snapshot,
    make_objects_case,
)


def synthetic_objects_pair(seed: int) -> ObjectsPair:
    case = make_objects_case(seed)
    digest = hashlib.sha256(f"objects-synth/{seed}".encode()).digest()
    shared = case.shared_zone_ids[0]
    b_ok = digest[0] % 2 == 0
    a_ok = not b_ok

    snap_a = make_final_snapshot(
        tick=9,
        cube_xyz=cube_xyz_in_zone(case, shared, success=a_ok),
        held_by=None,
        zone_id_for_put=shared,
    )
    snap_b = make_final_snapshot(
        tick=9,
        cube_xyz=cube_xyz_in_zone(case, shared, success=b_ok),
        held_by=None,
        zone_id_for_put=shared,
    )
    routes = hashlib.sha256(b"mock/mock/mock").hexdigest()[:16]
    return ObjectsPair(
        case=case,
        a=ObjectsBranchOutcome(
            final_snapshot=snap_a,
            rejected_moves=1,
            spatial_steps=4,
            replica_count=6,
        ),
        b=ObjectsBranchOutcome(
            final_snapshot=snap_b,
            rejected_moves=0,
            spatial_steps=4,
            replica_count=7,
        ),
        routes_fingerprint_a=routes,
        routes_fingerprint_b=routes,
    )