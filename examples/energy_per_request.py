"""Synthetic, offline energy-per-request evidence example."""

import json

from omniagent import EvidenceVerifier, Table
from omniagent.integrations import make_tool


def make_verifier():
    source = Table(
        b"api,build,energy,unit\n"
        b"cart,v1,12,J/request\n"
        b"cart,v2,12,J/request\n",
        "energy.csv",
    )

    return EvidenceVerifier(
        source,
        keys=["api", "build"],
        value="energy",
        unit="unit",
        expected=[
            {"api": "cart", "build": "v1"},
            {"api": "cart", "build": "v2"},
        ],
    )


def cases():
    good = [
        dict(api="cart", build="v1", energy="12",
             unit="J/request", ref="R1"),
        dict(api="cart", build="v2", energy="12",
             unit="J/request", ref="R2"),
    ]

    wrong = [dict(good[0], ref="R2"), dict(good[1])]

    missing = [dict(good[0]), dict(good[1])]
    del missing[0]["unit"]

    return {
        "correct": good,
        "wrong_reference": wrong,
        "missing_unit": missing,
    }


def main():
    check = make_tool(make_verifier())

    for name, records in cases().items():
        print(name, check(json.dumps(records)))


if __name__ == "__main__":
    main()
