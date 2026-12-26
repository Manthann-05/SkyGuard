from skyguard_worker.pipeline import PARITY_LAYERS, PIPELINE_LAYERS


def test_pipeline_layers_match_prd() -> None:
    assert PIPELINE_LAYERS == ("L0", "L1", "L2", "L3", "L4", "L5")
    assert PARITY_LAYERS == ("L0", "L1", "L3")
