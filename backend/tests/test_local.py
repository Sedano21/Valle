import sqlite3
from contextlib import closing

import pytest
from sqlalchemy import create_engine

from app.db import LOCAL
from app.local import crear_esquema, migrar

pytestmark = pytest.mark.skipif(not LOCAL, reason="solo aplica a la versión rápida")


def test_migrar_conserva_los_datos_y_rellena_lo_nuevo(tmp_path):
    archivo = tmp_path / "valle.db"
    motor = create_engine(f"sqlite:///{archivo.as_posix()}")
    crear_esquema(motor)
    motor.dispose()
    with closing(sqlite3.connect(archivo)) as c, c:
        c.execute("INSERT INTO almacenes (id, codigo, nombre, capacidad_kg) VALUES (7, 'A', 'Uno', 5)")
        c.execute("INSERT INTO auditoria (id, accion, entidad) VALUES (3, 'x', 'y')")
        # Así se vería una versión anterior: sin una columna y sin una tabla.
        c.execute("ALTER TABLE almacenes DROP COLUMN capacidad_kg")
        c.execute("DROP TABLE tramites")
    migrar(archivo)
    with closing(sqlite3.connect(archivo)) as c:
        assert c.execute("SELECT id, codigo, nombre, capacidad_kg FROM almacenes").fetchall() == [(7, "A", "Uno", 0)]
        assert c.execute("SELECT count(*) FROM tramites").fetchone() == (0,)
        with pytest.raises(sqlite3.IntegrityError, match="no se puede modificar"):
            c.execute("DELETE FROM auditoria")
    assert (tmp_path / "valle-anterior.db").exists()
