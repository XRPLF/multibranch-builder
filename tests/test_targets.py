"""The kind registry and the xrpld kind's options, plan and merge setup."""

import subprocess

import pytest

from multibranch_builder.cli import parse_set
from multibranch_builder.conf import BranchEntry, ConfError, parse_config_text
from multibranch_builder.targets import KINDS, for_base, for_config, for_name

XRPLD = KINDS["xrpld"]


def test_for_base_maps_rippled_and_xrpld_forks():
    assert for_base("XRPLF/xrpld") is XRPLD
    assert for_base("Transia-RnD/rippled") is XRPLD
    assert for_base("Transia-RnD/xrpld-cp-private") is XRPLD


def test_for_base_unknown_repo_is_conf_error():
    with pytest.raises(ConfError, match="no kind for base repository 'XRPLF/xrpl-py'"):
        for_base("XRPLF/xrpl-py")


def test_for_name_unknown_kind_is_conf_error():
    with pytest.raises(ConfError, match="unknown kind 'nope'"):
        for_name("nope")


def test_for_config_kind_header_wins_over_base():
    assert for_config(parse_config_text("kind xrpld\nbase XRPLF/xrpl-py main\n")) is XRPLD
    assert for_config(parse_config_text("base XRPLF/xrpld develop\n")) is XRPLD


def test_xrpld_options_default_and_normalise():
    assert XRPLD.validate_options({}) == {"force_supported": "OFF"}
    out = XRPLD.validate_options({"force_supported": "ON",
                                  "datagram": "https://github.com/XRPLF/xrpld/tree/dangell7/datagram"})
    assert out == {"force_supported": "ON", "datagram": "XRPLF/xrpld@dangell7/datagram"}
    assert XRPLD.validate_options({"datagram": "XRPLF/xrpld"})["datagram"] == "XRPLF/xrpld@datagram"
    assert XRPLD.validate_options({"version": "3.4.1+6c4808fd"}) == {"force_supported": "OFF",
                                                                   "version": "3.4.1+6c4808fd"}
    with pytest.raises(ConfError, match="semantic version"):
        XRPLD.validate_options({"version": "dangell7/x-3.4.1+6c4808fd"})


def test_xrpld_symbols_option_and_tag_suffix():
    assert XRPLD.validate_options({"symbols": "OFF"}) == {"force_supported": "OFF"}
    opts = XRPLD.validate_options({"symbols": "ON"})
    assert opts == {"force_supported": "OFF", "symbols": "ON"}
    assert XRPLD.image_suffix(opts) == "-sym"
    assert XRPLD.image_suffix({"datagram": "XRPLF/xrpld@datagram", "symbols": "ON"}) == "-dg-sym"
    assert XRPLD.image_suffix({"force_supported": "OFF"}) == ""
    with pytest.raises(ConfError, match="symbols must be ON or OFF"):
        XRPLD.validate_options({"symbols": "yes"})


def test_xrpld_ccache_option_returned_only_when_off():
    assert XRPLD.validate_options({"ccache": "ON"}) == {"force_supported": "OFF"}
    assert XRPLD.validate_options({"ccache": "OFF"}) == {"force_supported": "OFF", "ccache": "OFF"}
    with pytest.raises(ConfError, match="ccache must be ON or OFF"):
        XRPLD.validate_options({"ccache": "yes"})


def test_xrpld_renumber_and_ai_budget_options_returned_only_when_given():
    assert XRPLD.validate_options({}) == {"force_supported": "OFF"}
    assert XRPLD.validate_options({"renumber": "OFF"}) == {"force_supported": "OFF", "renumber": "OFF"}
    assert XRPLD.validate_options({"renumber": "ON"}) == {"force_supported": "OFF", "renumber": "ON"}
    assert XRPLD.validate_options({"ai_budget_usd": "25"}) == {"force_supported": "OFF", "ai_budget_usd": "25"}
    assert XRPLD.validate_options({"ai_budget_usd": "2.5"})["ai_budget_usd"] == "2.5"
    with pytest.raises(ConfError, match="renumber must be ON or OFF"):
        XRPLD.validate_options({"renumber": "no"})
    for bad in ("0", "-1", "five", "", "nan", "inf"):
        with pytest.raises(ConfError, match="ai_budget_usd must be a positive number"):
            XRPLD.validate_options({"ai_budget_usd": bad})


def test_xrpld_options_reject_unknown_key_and_bad_value():
    with pytest.raises(ConfError, match="does not accept option 'nope'"):
        XRPLD.validate_options({"nope": "1"})
    with pytest.raises(ConfError, match="ON or OFF"):
        XRPLD.validate_options({"force_supported": "yes"})


def test_xrpld_settings_reject_any_key():
    XRPLD.validate_settings({})
    with pytest.raises(ConfError, match="does not accept setting 'definitions'"):
        XRPLD.validate_settings({"definitions": "x"})


def test_xrpld_plan_prepends_datagram():
    a, b = BranchEntry("o", "r", "a"), BranchEntry("o", "r", "b")
    assert XRPLD.plan([a, b], {"datagram": "o/r@dg"}) == [BranchEntry("o", "r", "dg"), a, b]
    assert XRPLD.plan([a, b], {}) == [a, b]


def test_xrpld_image_suffix_marks_datagram():
    assert XRPLD.image_suffix({"datagram": "o/r@dg"}) == "-dg"
    assert XRPLD.image_suffix({}) == ""


def test_xrpld_prepare_is_a_noop(tmp_path):
    assert XRPLD.prepare(tmp_path, {}, {}) == ({}, [])


def test_xrpld_configure_merge_registers_driver_attributes_and_rerere(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    XRPLD.configure_merge(str(tmp_path), {})

    def config(key, cwd=tmp_path):
        return subprocess.run(["git", "config", key], cwd=cwd, text=True, capture_output=True).stdout.strip()

    assert config("merge.xrplregistry.driver").endswith("registry_merge.py %O %A %B %P")
    assert config("rerere.enabled") == "true" and config("rerere.autoUpdate") == "true"
    attributes = (tmp_path / ".git" / "info" / "attributes").read_text()
    assert attributes.count("merge=xrplregistry") == 5
    XRPLD.configure_merge(str(tmp_path), {"renumber": "ON"})
    assert (tmp_path / ".git" / "info" / "attributes").read_text() == attributes
    assert config("merge.xrplregistry.driver").endswith("registry_merge.py %O %A %B %P")

    pinned = tmp_path / "pinned"
    subprocess.run(["git", "init", "-q", str(pinned)], check=True)
    XRPLD.configure_merge(str(pinned), {"renumber": "OFF"})
    assert config("merge.xrplregistry.driver", pinned).endswith("registry_merge.py --no-renumber %O %A %B %P")


def test_parse_set_pairs():
    assert parse_set(["a=1", "b=x=y", "c="]) == {"a": "1", "b": "x=y", "c": ""}
    with pytest.raises(ConfError, match="KEY=VALUE"):
        parse_set(["bare"])
