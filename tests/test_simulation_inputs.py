"""Verify random simulation input selection failure handling."""

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.models.demographics_data import DemographicsData
from backend.models.economics_data import EconomicsData
from backend.models.weather_data import WeatherData
from backend.services.simulation_inputs import _random_record, select_random_inputs


def test_empty_input_table_fails_explicitly(monkeypatch):
    engine = create_engine("sqlite://")
    tables = [model.metadata.tables[model.__tablename__]
              for model in (WeatherData, EconomicsData, DemographicsData)]
    WeatherData.metadata.create_all(engine, tables=tables)
    monkeypatch.setattr("backend.services.simulation_inputs.secrets.randbelow", lambda count: 0)
    try:
        with Session(engine) as db:
            db.add_all([
                DemographicsData(name="valid", growth_per_decade=.06, people_per_home=10, metadata_json={}),
                EconomicsData(name="valid", recession_severity=30, metadata_json={}),
            ])
            db.commit()
            with pytest.raises(HTTPException) as error:
                select_random_inputs(db)
            assert error.value.status_code == 503
            assert "edp_weather_data is empty" in error.value.detail
    finally:
        engine.dispose()


def test_random_input_selection_refreshes_cached_database_record(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'simulation-inputs.db'}")
    table = DemographicsData.metadata.tables[DemographicsData.__tablename__]
    DemographicsData.metadata.create_all(engine, tables=[table])
    monkeypatch.setattr("backend.services.simulation_inputs.secrets.randbelow", lambda count: 0)
    try:
        with Session(engine) as selection_db:
            selected = DemographicsData(
                name="population", growth_per_decade=0.05, people_per_home=10, metadata_json={}
            )
            selection_db.add(selected)
            selection_db.commit()
            cached = _random_record(selection_db, DemographicsData, table)
            assert cached.growth_per_decade == 0.05

            with Session(engine) as update_db:
                updated = update_db.get(DemographicsData, selected.id)
                assert updated is not None
                updated.growth_per_decade = 0.12
                update_db.commit()

            refreshed = _random_record(selection_db, DemographicsData, table)
            assert refreshed is cached
            assert refreshed.growth_per_decade == 0.12
    finally:
        engine.dispose()
