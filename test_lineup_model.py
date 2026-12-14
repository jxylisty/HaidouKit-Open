import json
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
import pytest

import lineup_model


def load_desktop_app():
    path = Path(__file__).with_name("HaidouKit.pyw")
    loader = SourceFileLoader("haidou_open_test", str(path))
    spec = spec_from_loader("haidou_open_test", loader)
    module = module_from_spec(spec)
    loader.exec_module(module)
    return module


def _write_synthetic_dataset(root: Path):
    assets = root / "assets"
    aug_dir = assets / "augment_stats"
    aug_dir.mkdir(parents=True, exist_ok=True)

    # Synthetic DataDragon champions.json (including a >999 variant ID that must be ignored)
    champions = [
        {"id": 1, "name": "黑暗之女", "roles": ["mage", "support"], "info": {"attack": 2, "magic": 10, "defense": 3}, "stats": {"attackrange": 625}},
        {"id": 18, "name": "麦林炮手", "roles": ["marksman", "assassin"], "info": {"attack": 9, "magic": 3, "defense": 3}, "stats": {"attackrange": 550}},
        {"id": 22, "name": "寒冰射手", "roles": ["marksman", "support"], "info": {"attack": 7, "magic": 2, "defense": 3}, "stats": {"attackrange": 600}},
        {"id": 51, "name": "皮城女警", "roles": ["marksman"], "info": {"attack": 8, "magic": 2, "defense": 2}, "stats": {"attackrange": 650}},
        {"id": 54, "name": "熔岩巨兽", "roles": ["tank", "mage"], "info": {"attack": 5, "magic": 7, "defense": 9}, "stats": {"attackrange": 125}},
        {"id": 67, "name": "暗夜猎手", "roles": ["marksman", "assassin"], "info": {"attack": 10, "magic": 1, "defense": 1}, "stats": {"attackrange": 550}},
        {"id": 89, "name": "曙光女神", "roles": ["tank", "support"], "info": {"attack": 4, "magic": 3, "defense": 8}, "stats": {"attackrange": 125}},
        {"id": 99, "name": "光辉女郎", "roles": ["mage", "support"], "info": {"attack": 2, "magic": 9, "defense": 4}, "stats": {"attackrange": 550}},
        {"id": 103, "name": "九尾妖狐", "roles": ["mage", "assassin"], "info": {"attack": 3, "magic": 8, "defense": 4}, "stats": {"attackrange": 550}},
        {"id": 110, "name": "惩戒之箭", "roles": ["marksman", "mage"], "info": {"attack": 7, "magic": 4, "defense": 2}, "stats": {"attackrange": 575}},
        {"id": 134, "name": "暗黑元首", "roles": ["mage"], "info": {"attack": 2, "magic": 9, "defense": 3}, "stats": {"attackrange": 550}},
        {"id": 222, "name": "暴走萝莉", "roles": ["marksman"], "info": {"attack": 9, "magic": 2, "defense": 4}, "stats": {"attackrange": 525}},
        {"id": 60051, "name": "非法变体", "roles": ["marksman"], "info": {"attack": 9, "magic": 1, "defense": 1}, "stats": {"attackrange": 550}},
    ]
    (assets / "champions.json").write_text(json.dumps(champions, ensure_ascii=False), encoding="utf-8")

    aramhex = {
        "data": {
            "patch": "16.24",
            "heroes": {
                "1": {"byTierFull": {"黄金": [{"baselineWinRate": 0.50}]}},
                "18": {"byTierFull": {"黄金": [{"baselineWinRate": 0.51}]}},
                "22": {"byTierFull": {"黄金": [{"baselineWinRate": 0.44}]}},
                "51": {"byTierFull": {"黄金": [{"baselineWinRate": 0.46}]}},
                "54": {"byTierFull": {"黄金": [{"baselineWinRate": 0.54}]}},
                "67": {"byTierFull": {"黄金": [{"baselineWinRate": 0.48}]}},
                "89": {"byTierFull": {"黄金": [{"baselineWinRate": 0.53}]}},
                "99": {"byTierFull": {"黄金": [{"baselineWinRate": 0.52}]}},
                "103": {"byTierFull": {"黄金": [{"baselineWinRate": 0.55}]}},
                "110": {"byTierFull": {"黄金": [{"baselineWinRate": 0.45}]}},
                "134": {"byTierFull": {"黄金": [{"baselineWinRate": 0.51}]}},
                "222": {"byTierFull": {"黄金": [{"baselineWinRate": 0.49}]}},
            },
        }
    }
    (aug_dir / "aramhex.json").write_text(json.dumps(aramhex, ensure_ascii=False), encoding="utf-8")
    return lineup_model.LineupModel(root_dir=str(root)).ensure_loaded()


def test_dataset_loading_and_id_filtering(tmp_path):
    model = _write_synthetic_dataset(tmp_path)
    assert model.patch == "16.24"
    assert len(model.heroes) == 12
    assert 60051 not in model.heroes
    assert model.heroes[54]["winRate"] == 0.54


def test_predict_strict_antisymmetry(tmp_path):
    model = _write_synthetic_dataset(tmp_path)
    blue = [1, 22, 54, 89, 103]
    red = [51, 67, 99, 110, 222]

    res_br = model.predict(blue, red, ally_side="blue")
    res_rb = model.predict(red, blue, ally_side="blue")

    for mode in ("general", "base"):
        b_item = next(x for x in res_br["side"] if x["mode"] == mode)
        r_item = next(x for x in res_rb["side"] if x["mode"] == mode)
        assert abs((b_item["adjusted"] + r_item["adjusted"]) - 100.0) <= 0.15
        assert abs((b_item["base"] + r_item["base"]) - 100.0) <= 0.15


def test_predict_validation_errors(tmp_path):
    model = _write_synthetic_dataset(tmp_path)
    with pytest.raises(ValueError):
        model.predict([1, 2, 3, 4], [5, 6, 7, 8, 9])
    with pytest.raises(ValueError):
        model.predict([1, 2, 3, 4, 5], [5, 6, 7, 8, 9])


def test_high_winrate_team_beats_low_winrate_team(tmp_path):
    model = _write_synthetic_dataset(tmp_path)
    ranked = sorted(model.heroes.values(), key=lambda h: h["winRate"])
    low5 = [h["id"] for h in ranked[:5]]
    high5 = [h["id"] for h in ranked[-5:]]

    res = model.predict(high5, low5)
    general = next(x for x in res["side"] if x["mode"] == "general")
    base = next(x for x in res["side"] if x["mode"] == "base")
    assert base["adjusted"] > 55.0
    assert general["adjusted"] > 55.0


def test_all_ad_and_no_frontline_penalties(tmp_path):
    model = _write_synthetic_dataset(tmp_path)
    all_ad_squishy = [18, 22, 51, 67, 222]
    balanced_front = [54, 89, 1, 103, 134]

    res = model.predict(all_ad_squishy, balanced_front)
    general = next(x for x in res["side"] if x["mode"] == "general")
    assert general["correction"] < 0
    labels = [f["label"] for f in res["factors"]]
    assert any("物理" in lbl for lbl in labels)
    assert any("前排" in lbl for lbl in labels)


def test_identical_structural_traits_cancel_out(tmp_path):
    model = _write_synthetic_dataset(tmp_path)
    team_a = [54, 22, 51, 1, 103]
    team_b = [89, 18, 222, 99, 134]
    res = model.predict(team_a, team_b)
    labels = [f["label"] for f in res["factors"]]
    assert "我方混合伤害均衡" not in labels
    assert "对方混合伤害均衡" not in labels
    assert "我方前排结构合理" not in labels
    assert "对方前排结构合理" not in labels


def test_unknown_champion_id_graceful(tmp_path):
    model = _write_synthetic_dataset(tmp_path)
    res = model.predict([9991, 9992, 9993, 9994, 9995], [1, 18, 54, 89, 103])
    assert res["ok"] is True
    general = next(x for x in res["side"] if x["mode"] == "general")
    assert 15.0 <= general["adjusted"] <= 85.0


def test_bridge_predict_lineup_runs_local_model():
    app = load_desktop_app()
    bridge = app.BridgeAPI.__new__(app.BridgeAPI)
    res = bridge.predict_lineup([1, 22, 54, 89, 103], [51, 67, 99, 110, 222])
    assert res["ok"] is True
    assert res["source"] == "local"
    assert [m["mode"] for m in res["side"]] == ["general", "base"]
