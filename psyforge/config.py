"""CLI configuration and route validation."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pfkit.contracts import Actor, Backend, Route

Profile = Literal["mock", "local", "cloud"]

_DEFAULT_ROUTES: dict[str, Route] = {
    "mother": Route(backend="mock", model="mock"),
    "self": Route(backend="mock", model="mock"),
    "brother": Route(backend="mock", model="mock"),
    "client": Route(backend="mock", model="mock"),
    "psych": Route(backend="mock", model="mock"),
}


@dataclass(frozen=True)
class AppConfig:
    profile: Profile
    routes: dict[Actor, Route]
    allow_cloud: bool
    max_requests: int | None
    local_model: str
    cloud_model: str
    budget_per_pair: int = 32


def _route_from_json(data: dict) -> Route:
    return Route.model_validate(data)


def load_routes_file(path: Path | None) -> dict[str, Route]:
    if path is None:
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {k: _route_from_json(v) for k, v in raw.items()}


def build_config(
    profile: Profile,
    *,
    routes_file: Path | None = None,
    allow_cloud: bool = False,
    max_requests: int | None = None,
) -> AppConfig:
    local_model = os.environ.get("PF_LOCAL_MODEL", "qwen2.5:7b-instruct")
    cloud_model = os.environ.get("PF_CLOUD_MODEL", "deepseek-chat")
    routes: dict[Actor, Route] = {k: v for k, v in _DEFAULT_ROUTES.items()}  # type: ignore[assignment]
    overrides = load_routes_file(routes_file)
    for actor, route in overrides.items():
        routes[actor]  # validate key
        routes[actor] = route  # type: ignore[index]

    if profile == "mock":
        for actor in routes:
            routes[actor] = Route(backend="mock", model="mock")  # type: ignore[index]
    elif profile == "local":
        for actor in routes:
            if routes[actor].backend == "deepseek":
                raise ValueError(f"cloud route blocked for {actor} in local profile")
            if routes[actor].backend == "mock":
                routes[actor] = Route(backend="ollama", model=local_model)  # type: ignore[index]
    elif profile == "cloud":
        if not allow_cloud:
            raise ValueError("cloud profile requires --allow-cloud")
        if max_requests is None:
            raise ValueError("cloud profile requires --max-requests")

    allowed_backends: dict[Profile, set[Backend]] = {
        "mock": {"mock"},
        "local": {"mock", "ollama"},
        "cloud": {"mock", "ollama", "deepseek"},
    }
    for actor, route in routes.items():
        if route.backend not in allowed_backends[profile]:
            raise ValueError(f"backend {route.backend} not allowed in {profile} for {actor}")

    if profile == "local":
        for actor, route in routes.items():
            if route.backend == "ollama" and not route.model:
                routes[actor] = Route(backend="ollama", model=local_model, timeout_s=route.timeout_s)  # type: ignore[index]

    return AppConfig(
        profile=profile,
        routes=routes,
        allow_cloud=allow_cloud,
        max_requests=max_requests,
        local_model=local_model,
        cloud_model=cloud_model,
    )


def route_for_actor(config: AppConfig, actor: Actor) -> Route:
    route = config.routes[actor]
    if config.profile == "local" and route.backend == "ollama":
        return Route(
            backend="ollama",
            model=config.local_model if route.model in ("", "mock") else route.model,
            timeout_s=route.timeout_s,
            max_tokens=route.max_tokens,
        )
    if config.profile == "cloud" and route.backend == "deepseek":
        return Route(
            backend="deepseek",
            model=config.cloud_model if route.model in ("", "mock") else route.model,
            timeout_s=route.timeout_s,
            max_tokens=route.max_tokens,
        )
    return route