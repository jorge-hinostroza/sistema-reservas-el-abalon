from datetime import datetime, timedelta
from flask import session
import mysql.connector
from config import *

HORA_INICIO = 8
HORA_FIN = 18

def get_db():
    return mysql.connector.connect(
        host=MYSQL_HOST,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        database=MYSQL_DB
    )

def generar_slots(fecha):
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    slots = []
    for hora in range(HORA_INICIO, HORA_FIN + 1):
        hora_str = f"{hora:02d}:00"
        ocupado = False
        cursor.execute("""
            SELECT COUNT(*) as total FROM reservas
            WHERE fecha_reserva = %s AND hora_reserva = %s
            AND estado_reserva IN ('pendiente', 'confirmada', 'activa')
        """, (fecha, hora_str))
        reservas_count = cursor.fetchone()['total']
        cursor.execute("""
            SELECT COUNT(*) as total FROM mesas
            WHERE esta_activo = 1
        """)
        mesas_count = cursor.fetchone()['total']
        ocupado = reservas_count >= mesas_count
        slots.append({
            'hora': hora_str,
            'disponible': not ocupado
        })
    cursor.close()
    conexion.close()
    return slots

def obtener_mesas_disponibles(fecha, hora, personas):
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("""
        SELECT m.* FROM mesas m
        WHERE m.esta_activo = 1
        AND m.capacidad >= %s
        AND m.id NOT IN (
            SELECT r.mesa_id FROM reservas r
            WHERE r.fecha_reserva = %s
            AND r.hora_reserva = %s
            AND r.estado_reserva IN ('pendiente', 'confirmada', 'activa')
        )
        ORDER BY m.capacidad ASC
    """, (personas, fecha, hora))
    mesas = cursor.fetchall()
    cursor.close()
    conexion.close()
    return mesas

def asignar_mesa(fecha, hora, personas):
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    try:
        cursor.execute("START TRANSACTION")
        cursor.execute("""
            SELECT m.* FROM mesas m
            WHERE m.esta_activo = 1
            AND m.capacidad >= %s
            AND m.id NOT IN (
                SELECT r.mesa_id FROM reservas r
                WHERE r.fecha_reserva = %s
                AND r.hora_reserva = %s
                AND r.estado_reserva IN ('pendiente', 'confirmada', 'activa')
                FOR UPDATE
            )
            ORDER BY m.capacidad ASC
            LIMIT 1
        """, (personas, fecha, hora))
        mesa = cursor.fetchone()
        if not mesa:
            conexion.rollback()
            return None
        conexion.commit()
        return mesa
    except Exception:
        conexion.rollback()
        return None
    finally:
        cursor.close()
        conexion.close()

def verificar_disponibilidad(fecha, hora, mesa_id):
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("""
        SELECT COUNT(*) as total FROM reservas
        WHERE fecha_reserva = %s
        AND hora_reserva = %s
        AND mesa_id = %s
        AND estado_reserva IN ('pendiente', 'confirmada', 'activa')
    """, (fecha, hora, mesa_id))
    count = cursor.fetchone()['total']
    cursor.close()
    conexion.close()
    return count == 0

def enviar_email_confirmacion(reserva, usuario):
    try:
        import smtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart
        from config import SMTP_SERVER, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD

        msg = MIMEMultipart()
        msg['From'] = SMTP_USERNAME
        msg['To'] = usuario['correo_electronico']
        msg['Subject'] = "Reserva Confirmada - El Abalón"
        body = f"""
        Hola {usuario['nombre_completo']},

        Tu reserva ha sido registrada correctamente.

        Detalles:
        - Fecha: {reserva['fecha_reserva']}
        - Hora: {reserva['hora_reserva']}
        - Mesa: {reserva.get('mesa_nombre', reserva['mesa_id'])}
        - Personas: {reserva['cantidad_personas']}

        ¡Te esperamos!
        """
        msg.attach(MIMEText(body, 'plain'))
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(SMTP_USERNAME, SMTP_PASSWORD)
        server.send_message(msg)
        server.quit()
    except Exception:
        pass

def enviar_email_cancelacion(reserva, usuario):
    try:
        import smtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart
        from config import SMTP_SERVER, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD

        msg = MIMEMultipart()
        msg['From'] = SMTP_USERNAME
        msg['To'] = usuario['correo_electronico']
        msg['Subject'] = "Reserva Cancelada - El Abalón"
        body = f"""
        Hola {usuario['nombre_completo']},

        Tu reserva ha sido cancelada.

        Detalles:
        - Fecha: {reserva['fecha_reserva']}
        - Hora: {reserva['hora_reserva']}
        - Mesa: {reserva.get('mesa_nombre', reserva['mesa_id'])}

        Si fue un error, puedes realizar una nueva reserva desde nuestra web.
        """
        msg.attach(MIMEText(body, 'plain'))
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(SMTP_USERNAME, SMTP_PASSWORD)
        server.send_message(msg)
        server.quit()
    except Exception:
        pass
