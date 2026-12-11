import os
import sqlite3
import tempfile
import unicodedata
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from dotenv import load_dotenv

load_dotenv()

DB_PATH = os.getenv("DB_PATH", "data/medibot.db")

INFO_CENTRO = {
    "nombre": "Centro de Salud Integral San Martín",
    "direccion": "Av. Grau 1450, Cercado de Lima",
    "horario_atencion": "Lunes a sábado de 08:00 a 19:00 (turnos cada hora)",
    "requisitos": "Presentar DNI físico o digital y acudir 15 minutos antes de la cita.",
    "telefono_recepcion": "(01) 428-9100",
    "emergencias": "Atención de emergencias las 24 horas en el Pabellón B o llamando al 106 (SAMU).",
}


def _normalizar(texto: str) -> str:
    """Elimina tildes y pasa a minúsculas para comparar especialidades sin errores."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto.strip().lower())
        if unicodedata.category(c) != "Mn"
    )
    return sin_tildes


def get_connection() -> sqlite3.Connection:
    """Abre una conexión SQLite segura para entornos concurrentes y servidores web."""
    ruta_db = os.getenv("DB_PATH", DB_PATH)
    try:
        Path(ruta_db).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(ruta_db, timeout=30, check_same_thread=False)
    except (OSError, sqlite3.OperationalError):
        fallback_db = os.path.join(tempfile.gettempdir(), "medibot.db")
        conn = sqlite3.connect(fallback_db, timeout=30, check_same_thread=False)

    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    """Crea las tablas del modelo y carga datos simulados si la BD está vacía."""
    with closing(get_connection()) as conn:
        with conn:
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pacientes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre TEXT NOT NULL,
                    correo TEXT NOT NULL,
                    telefono TEXT NOT NULL
                );
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS especialidades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre TEXT NOT NULL UNIQUE
                );
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS medicos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre TEXT NOT NULL,
                    especialidad_id INTEGER NOT NULL,
                    FOREIGN KEY (especialidad_id) REFERENCES especialidades(id)
                );
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS turnos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    paciente_id INTEGER NOT NULL,
                    medico_id INTEGER NOT NULL,
                    fecha TEXT NOT NULL,
                    hora TEXT NOT NULL,
                    estado TEXT NOT NULL DEFAULT 'confirmado',
                    canal TEXT NOT NULL DEFAULT 'Web',
                    FOREIGN KEY (paciente_id) REFERENCES pacientes(id),
                    FOREIGN KEY (medico_id) REFERENCES medicos(id)
                );
            """)

    seed_data()


def seed_data() -> None:
    """Inserta especialidades, médicos, pacientes y turnos ficticios iniciales."""
    with closing(get_connection()) as conn:
        with conn:
            cursor = conn.cursor()
            count = cursor.execute("SELECT COUNT(*) FROM especialidades").fetchone()[0]
            if count > 0:
                return

            especialidades = [
                "Medicina General",
                "Pediatría",
                "Ginecología",
                "Odontología",
                "Cardiología",
            ]
            cursor.executemany(
                "INSERT OR IGNORE INTO especialidades (nombre) VALUES (?)",
                [(esp,) for esp in especialidades],
            )

            if cursor.execute("SELECT COUNT(*) FROM medicos").fetchone()[0] == 0:
                medicos = [
                    ("Dr. Carlos Mendoza", 1),
                    ("Dra. Elena Quispe", 1),
                    ("Dra. Valeria Paredes", 2),
                    ("Dra. Sofía Huamán", 3),
                    ("Dr. Javier Rojas", 4),
                    ("Dr. Andrés Valverde", 5),
                ]
                cursor.executemany(
                    "INSERT INTO medicos (nombre, especialidad_id) VALUES (?, ?)",
                    medicos,
                )

            if cursor.execute("SELECT COUNT(*) FROM pacientes").fetchone()[0] == 0:
                pacientes = [
                    ("Lucía Fernández", "lucia.fernandez@ejemplo.com", "51987654321"),
                    ("Mateo Salazar", "mateo.salazar@ejemplo.com", "51912345678"),
                    ("Camila Torres", "camila.torres@ejemplo.com", "51945678912"),
                    ("Diego Castillo", "diego.castillo@ejemplo.com", "51978912345"),
                    ("Mariana Ríos", "mariana.rios@ejemplo.com", "51932165498"),
                    ("Jorge Chávez", "jorge.chavez@ejemplo.com", "51965498732"),
                ]
                cursor.executemany(
                    "INSERT INTO pacientes (nombre, correo, telefono) VALUES (?, ?, ?)",
                    pacientes,
                )

            if cursor.execute("SELECT COUNT(*) FROM turnos").fetchone()[0] == 0:
                hoy = datetime.now().strftime("%Y-%m-%d")
                manana = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

                turnos_iniciales = [
                    (1, 1, hoy, "09:00", "confirmado", "Web"),
                    (2, 3, hoy, "10:00", "confirmado", "WhatsApp"),
                    (3, 4, hoy, "10:00", "confirmado", "Web"),
                    (4, 5, hoy, "11:00", "pendiente", "WhatsApp"),
                    (5, 6, hoy, "11:00", "confirmado", "Web"),
                    (6, 2, hoy, "16:00", "cancelado", "Web"),
                    (1, 3, manana, "09:00", "confirmado", "WhatsApp"),
                    (2, 1, manana, "10:00", "confirmado", "Web"),
                    (3, 5, manana, "15:00", "pendiente", "Web"),
                    (4, 6, manana, "16:00", "confirmado", "WhatsApp"),
                ]
                cursor.executemany(
                    """
                    INSERT INTO turnos (paciente_id, medico_id, fecha, hora, estado, canal)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    turnos_iniciales,
                )


def obtener_contexto_centro() -> str:
    """Devuelve el contexto estructurado del centro para inyectar en el prompt del chatbot."""
    with closing(get_connection()) as conn:
        filas = conn.execute("""
            SELECT e.nombre AS especialidad, m.nombre AS medico
            FROM medicos m
            JOIN especialidades e ON m.especialidad_id = e.id
            ORDER BY e.id, m.id
        """).fetchall()

    por_esp: Dict[str, List[str]] = {}
    for f in filas:
        por_esp.setdefault(f["especialidad"], []).append(f["medico"])

    listado_esp = "\n".join(
        f"- {esp}: {', '.join(meds)}" for esp, meds in por_esp.items()
    )

    return (
        f"Centro: {INFO_CENTRO['nombre']}\n"
        f"Dirección: {INFO_CENTRO['direccion']}\n"
        f"Horario de atención: {INFO_CENTRO['horario_atencion']}\n"
        f"Requisitos para la cita: {INFO_CENTRO['requisitos']}\n"
        f"Teléfono de recepción: {INFO_CENTRO['telefono_recepcion']}\n"
        f"Urgencias: {INFO_CENTRO['emergencias']}\n"
        f"Especialidades y médicos disponibles:\n{listado_esp}"
    )


def verificar_disponibilidad(
    especialidad: str, fecha: str, hora: str
) -> Tuple[bool, Optional[int], Optional[str], str]:
    """
    Comprueba si existe al menos un médico libre para la especialidad, fecha y hora dadas.
    Retorna: (disponible, medico_id, medico_nombre, mensaje)
    """
    esp_norm = _normalizar(especialidad)

    with closing(get_connection()) as conn:
        especialidades = conn.execute("SELECT id, nombre FROM especialidades").fetchall()
        esp_match = next(
            (e for e in especialidades if _normalizar(e["nombre"]) == esp_norm),
            None,
        )
        if not esp_match:
            disponibles = ", ".join(e["nombre"] for e in especialidades)
            return False, None, None, f"La especialidad '{especialidad}' no está disponible. Opciones: {disponibles}."

        medicos = conn.execute(
            "SELECT id, nombre FROM medicos WHERE especialidad_id = ?",
            (esp_match["id"],),
        ).fetchall()

        for med in medicos:
            ocupado = conn.execute(
                """
                SELECT COUNT(*) FROM turnos
                WHERE medico_id = ? AND fecha = ? AND hora = ? AND estado != 'cancelado'
                """,
                (med["id"], fecha, hora),
            ).fetchone()[0]

            if ocupado == 0:
                return True, med["id"], med["nombre"], f"Horario disponible con {med['nombre']}."

    return False, None, None, f"No hay cupos libres en {esp_match['nombre']} para el {fecha} a las {hora}."


def registrar_turno(
    nombre_paciente: str,
    correo: str,
    telefono: str,
    especialidad: str,
    fecha: str,
    hora: str,
    canal: str = "Web",
) -> Dict[str, Any]:
    """Valida disponibilidad, registra o reutiliza al paciente e inserta el turno."""
    disponible, medico_id, medico_nombre, mensaje = verificar_disponibilidad(
        especialidad, fecha, hora
    )
    if not disponible or medico_id is None:
        return {"ok": False, "mensaje": mensaje}

    with closing(get_connection()) as conn:
        with conn:
            cursor = conn.cursor()
            paciente = cursor.execute(
                "SELECT id FROM pacientes WHERE correo = ? OR telefono = ?",
                (correo.strip(), telefono.strip()),
            ).fetchone()

            if paciente:
                paciente_id = paciente["id"]
            else:
                cursor.execute(
                    "INSERT INTO pacientes (nombre, correo, telefono) VALUES (?, ?, ?)",
                    (nombre_paciente.strip(), correo.strip(), telefono.strip()),
                )
                paciente_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO turnos (paciente_id, medico_id, fecha, hora, estado, canal)
                VALUES (?, ?, ?, ?, 'confirmado', ?)
                """,
                (paciente_id, medico_id, fecha, hora, canal),
            )
            turno_id = cursor.lastrowid

    return {
        "ok": True,
        "turno_id": turno_id,
        "paciente": nombre_paciente.strip(),
        "correo": correo.strip(),
        "telefono": telefono.strip(),
        "especialidad": especialidad,
        "medico": medico_nombre,
        "fecha": fecha,
        "hora": hora,
        "estado": "confirmado",
        "canal": canal,
        "mensaje": f"Turno #{turno_id} confirmado con {medico_nombre} ({especialidad}) el {fecha} a las {hora}.",
    }


def listar_turnos(fecha: Optional[str] = None) -> List[Dict[str, Any]]:
    """Lista los turnos registrados con datos de paciente, médico y especialidad."""
    query = """
        SELECT
            t.id,
            p.nombre AS paciente,
            p.correo,
            p.telefono,
            e.nombre AS especialidad,
            m.nombre AS medico,
            t.fecha,
            t.hora,
            t.estado,
            t.canal
        FROM turnos t
        JOIN pacientes p ON t.paciente_id = p.id
        JOIN medicos m ON t.medico_id = m.id
        JOIN especialidades e ON m.especialidad_id = e.id
    """
    params: Tuple[Any, ...] = ()
    if fecha:
        query += " WHERE t.fecha = ?"
        params = (fecha,)
    query += " ORDER BY t.fecha ASC, t.hora ASC"

    with closing(get_connection()) as conn:
        filas = conn.execute(query, params).fetchall()
    return [dict(f) for f in filas]


def actualizar_estado_turno(turno_id: int, nuevo_estado: str) -> bool:
    """Actualiza el estado de un turno (confirmado, pendiente, cancelado)."""
    if nuevo_estado not in ("confirmado", "pendiente", "cancelado"):
        return False
    with closing(get_connection()) as conn:
        with conn:
            cursor = conn.execute(
                "UPDATE turnos SET estado = ? WHERE id = ?",
                (nuevo_estado, turno_id),
            )
            return cursor.rowcount > 0


def obtener_metricas() -> Dict[str, Any]:
    """Agrupa indicadores para el dashboard de Streamlit."""
    with closing(get_connection()) as conn:
        total = conn.execute("SELECT COUNT(*) FROM turnos").fetchone()[0]

        por_especialidad = [
            dict(r) for r in conn.execute("""
                SELECT e.nombre AS especialidad, COUNT(t.id) AS cantidad
                FROM turnos t
                JOIN medicos m ON t.medico_id = m.id
                JOIN especialidades e ON m.especialidad_id = e.id
                GROUP BY e.nombre
                ORDER BY cantidad DESC
            """).fetchall()
        ]

        por_canal = [
            dict(r) for r in conn.execute("""
                SELECT canal, COUNT(*) AS cantidad
                FROM turnos
                GROUP BY canal
            """).fetchall()
        ]

        por_estado = [
            dict(r) for r in conn.execute("""
                SELECT estado, COUNT(*) AS cantidad
                FROM turnos
                GROUP BY estado
            """).fetchall()
        ]

        por_hora = [
            dict(r) for r in conn.execute("""
                SELECT hora, COUNT(*) AS cantidad
                FROM turnos
                GROUP BY hora
                ORDER BY hora ASC
            """).fetchall()
        ]

    return {
        "total_turnos": total,
        "por_especialidad": por_especialidad,
        "por_canal": por_canal,
        "por_estado": por_estado,
        "por_hora": por_hora,
    }


if __name__ == "__main__":
    init_db()
    turnos = listar_turnos()
    print(f"Base de datos inicializada en '{DB_PATH}'. Turnos cargados: {len(turnos)}")
    print("Ejemplo de verificación:", verificar_disponibilidad("Cardiología", turnos[0]["fecha"], "10:00"))