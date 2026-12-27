"""Real-event false-alarm suite manifest (PRD §5).

Genuine extreme meteorological events must NOT be flagged as sensor faults.
"""

from datetime import UTC, datetime

from skyguard_ml.types import ClimateRegime, RealEventWindow

REAL_EVENT_WINDOWS: tuple[RealEventWindow, ...] = (
    RealEventWindow(
        id="cyclone-biparjoy-2023",
        name="Cyclone Biparjoy",
        category="cyclone",
        start_utc=datetime(2023, 6, 13, 0, 0, tzinfo=UTC),
        end_utc=datetime(2023, 6, 17, 0, 0, tzinfo=UTC),
        affected_regimes=(ClimateRegime.COAST, ClimateRegime.DESERT),
        affected_station_ids=("IND-GJ-DWAK", "IND-GJ-BHUJ", "IND-RJ-BARM"),
        notes="Rapid pressure drop and saturated RH over Gujarat and SW Rajasthan.",
    ),
    RealEventWindow(
        id="cyclone-michaung-2023",
        name="Cyclone Michaung",
        category="cyclone",
        start_utc=datetime(2023, 12, 3, 0, 0, tzinfo=UTC),
        end_utc=datetime(2023, 12, 6, 12, 0, tzinfo=UTC),
        affected_regimes=(ClimateRegime.COAST,),
        affected_station_ids=("IND-TN-CHEN", "IND-AP-VISA"),
        notes=(
            "Intense Bay of Bengal coastal depression with heavy RH saturation and pressure fall."
        ),
    ),
    RealEventWindow(
        id="cyclone-remal-2024",
        name="Cyclone Remal",
        category="cyclone",
        start_utc=datetime(2024, 5, 25, 12, 0, tzinfo=UTC),
        end_utc=datetime(2024, 5, 28, 12, 0, tzinfo=UTC),
        affected_regimes=(ClimateRegime.PLAINS, ClimateRegime.HILLS),
        affected_station_ids=("IND-WB-KOLK", "IND-ML-SHIL"),
        notes="Sharp cyclonic pressure dip and persistent high humidity across Bengal/Meghalaya.",
    ),
    RealEventWindow(
        id="heatwave-north-2024",
        name="May 2024 North India Heatwave",
        category="heatwave",
        start_utc=datetime(2024, 5, 25, 0, 0, tzinfo=UTC),
        end_utc=datetime(2024, 5, 31, 0, 0, tzinfo=UTC),
        affected_regimes=(ClimateRegime.PLAINS, ClimateRegime.DESERT),
        affected_station_ids=(
            "IND-DEL-SAFD",
            "IND-DEL-PALM",
            "IND-DEL-MUNG",
            "IND-HR-GUR",
            "IND-UP-NOID",
            "IND-RJ-CHUR",
            "IND-RJ-BIKA",
            "IND-RJ-JODH",
        ),
        notes="Coherent regional extreme heat (45–49 °C). Genuine event unless a station diverges.",
    ),
    RealEventWindow(
        id="monsoon-onset-2024",
        name="Southwest Monsoon Onset (Kerala/Konkan)",
        category="monsoon_onset",
        start_utc=datetime(2024, 5, 30, 0, 0, tzinfo=UTC),
        end_utc=datetime(2024, 6, 12, 0, 0, tzinfo=UTC),
        affected_regimes=(ClimateRegime.COAST,),
        affected_station_ids=("IND-KL-TRIV", "IND-KL-KOCH", "IND-GA-PANJ", "IND-MH-MUMB"),
        notes="Prolonged RH near 95–100% while T and P continue normal diurnal/synoptic movement.",
    ),
)
