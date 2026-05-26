from flask import Blueprint, render_template, request, redirect, flash, session, jsonify
from functools import wraps
import mysql.connector
from config import *
from datetime import datetime, timedelta
from db_reservas import generar_slots, asignar_mesa, verificar_disponibilidad, obtener_mesas_disponibles, enviar_email_confirmacion, enviar_email_cancelacion

reservas_bp = Blueprint('reservas', __name__)

def get_db():
    return mysql.connector.connect(
        host=MYSQL_HOST,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        database=MYSQL_DB
    )

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('usuario_rol') != 'admin':
            flash("No tienes permisos para acceder a esta sección")
            return redirect('/menu')
        return f(*args, **kwargs)
    return decorated_function

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'usuario_id' not in session:
            flash("Debes iniciar sesión primero")
            return redirect('/login')
        return f(*args, **kwargs)
    return decorated_function

@reservas_bp.route('/reservas')
@login_required
def reservas():
    hoy = datetime.now().strftime('%Y-%m-%d')
    hoy_max = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
    return render_template('reservas/index.html', hoy=hoy, hoy_max=hoy_max)

@reservas_bp.route('/reservas/crear')
@login_required
def crear_reserva():
    fecha = request.args.get('fecha')
    hora = request.args.get('hora')
    if not fecha or not hora:
        flash("Seleccione fecha y hora")
        return redirect('/reservas')
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("SELECT * FROM usuarios WHERE id = %s", (session['usuario_id'],))
    usuario = cursor.fetchone()
    cursor.close()
    conexion.close()
    return render_template('reservas/crear.html', fecha=fecha, hora=hora, usuario=usuario)

@reservas_bp.route('/reservas/guardar', methods=['POST'])
@login_required
def guardar_reserva():
    fecha = request.form['fecha']
    hora = request.form['hora']
    personas = int(request.form['cantidad_personas'])
    nombre = request.form['nombre']
    celular = request.form['celular']
    correo = request.form['correo']
    motivo = request.form['motivo']
    nota = request.form['nota']
    fecha_reserva_dt = datetime.strptime(fecha, '%Y-%m-%d')
    hoy = datetime.now()
    if fecha_reserva_dt > hoy + timedelta(days=30):
        flash("Solo se puede reservar con máximo 30 días de anticipación")
        return redirect('/reservas')
    hora_reserva_dt = datetime.strptime(f"{fecha} {hora}", '%Y-%m-%d %H:%M')
    if hora_reserva_dt < hoy + timedelta(hours=2):
        flash("La reserva debe hacerse al menos 2 horas antes")
        return redirect('/reservas')
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("""
        SELECT MAX(capacidad) as max_cap FROM mesas WHERE esta_activo = 1
    """)
    max_cap = cursor.fetchone()['max_cap']
    if max_cap and personas > max_cap:
        flash(f"Capacidad máxima disponible es de {max_cap} personas")
        cursor.close()
        conexion.close()
        return redirect('/reservas')
    mesa = asignar_mesa(fecha, hora, personas)
    if not mesa:
        flash("No hay mesas disponibles en ese horario")
        cursor.close()
        conexion.close()
        return redirect('/reservas')
    cursor.execute("""
        INSERT INTO reservas
        (mesa_id, nombre_titular, numero_celular, correo_titular,
         fecha_reserva, hora_reserva, cantidad_personas, motivo,
         sugerencias, estado_reserva)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (mesa['id'], nombre, celular, correo, fecha, hora, personas, motivo, nota, 'pendiente'))
    conexion.commit()
    reserva_id = cursor.lastrowid
    cursor.execute("SELECT * FROM reservas WHERE id = %s", (reserva_id,))
    reserva = cursor.fetchone()
    cursor.execute("SELECT * FROM usuarios WHERE id = %s", (session['usuario_id'],))
    usuario = cursor.fetchone()
    cursor.close()
    conexion.close()
    enviar_email_confirmacion(reserva, usuario)
    flash(f"Reserva registrada - Mesa {mesa['numero_mesa']}")
    return redirect(f'/reservas/confirmacion/{reserva_id}')

@reservas_bp.route('/reservas/confirmacion/<int:id>')
def confirmacion_reserva(id):
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("""
        SELECT r.*, m.numero_mesa as mesa_nombre
        FROM reservas r
        JOIN mesas m ON r.mesa_id = m.id
        WHERE r.id = %s
    """, (id,))
    reserva = cursor.fetchone()
    cursor.close()
    conexion.close()
    return render_template('reservas/confirmacion.html', reserva=reserva)

@reservas_bp.route('/mis-reservas')
@login_required
def mis_reservas():
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("""
        SELECT r.*, m.numero_mesa as mesa_nombre
        FROM reservas r
        JOIN mesas m ON r.mesa_id = m.id
        WHERE r.correo_titular = (
            SELECT correo_electronico FROM usuarios WHERE id = %s
        )
        ORDER BY r.fecha_reserva DESC, r.hora_reserva DESC
    """, (session['usuario_id'],))
    reservas = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template('reservas/mis_reservas.html', reservas=reservas)

@reservas_bp.route('/mis-reservas/cancelar/<int:id>', methods=['POST'])
@login_required
def cancelar_reserva(id):
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("SELECT * FROM reservas WHERE id = %s", (id,))
    reserva = cursor.fetchone()
    if not reserva:
        flash("Reserva no encontrada")
        cursor.close()
        conexion.close()
        return redirect('/mis-reservas')
    fecha_reserva_dt = datetime.strptime(f"{reserva['fecha_reserva']} {reserva['hora_reserva']}", '%Y-%m-%d %H:%M')
    if fecha_reserva_dt < datetime.now():
        flash("No se puede cancelar una reserva pasada")
        cursor.close()
        conexion.close()
        return redirect('/mis-reservas')
    cursor.execute("""
        UPDATE reservas SET estado_reserva = 'cancelada'
        WHERE id = %s
    """, (id,))
    conexion.commit()
    cursor.execute("SELECT * FROM usuarios WHERE id = %s", (session['usuario_id'],))
    usuario = cursor.fetchone()
    cursor.close()
    conexion.close()
    enviar_email_cancelacion(reserva, usuario)
    flash("Reserva cancelada")
    return redirect('/mis-reservas')

@reservas_bp.route('/api/disponibilidad')
def api_disponibilidad():
    fecha = request.args.get('fecha')
    if not fecha:
        return jsonify({'error': 'Fecha requerida'}), 400
    slots = generar_slots(fecha)
    return jsonify({'fecha': fecha, 'slots': slots})

@reservas_bp.route('/admin/reservas')
@admin_required
def admin_reservas():
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    query = """
        SELECT r.*, m.numero_mesa as mesa_nombre
        FROM reservas r
        JOIN mesas m ON r.mesa_id = m.id
        WHERE 1=1
    """
    params = []
    filtro_fecha = request.args.get('fecha')
    filtro_estado = request.args.get('estado')
    filtro_mesa = request.args.get('mesa_id')
    if filtro_fecha:
        query += " AND r.fecha_reserva = %s"
        params.append(filtro_fecha)
    if filtro_estado:
        query += " AND r.estado_reserva = %s"
        params.append(filtro_estado)
    if filtro_mesa:
        query += " AND r.mesa_id = %s"
        params.append(filtro_mesa)
    query += " ORDER BY r.fecha_reserva DESC, r.hora_reserva ASC"
    cursor.execute(query, params)
    reservas = cursor.fetchall()
    cursor.execute("SELECT id, numero_mesa FROM mesas WHERE esta_activo = 1 ORDER BY numero_mesa")
    mesas = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template('admin/reservas.html', reservas=reservas, mesas=mesas,
                           filtro_fecha=filtro_fecha, filtro_estado=filtro_estado, filtro_mesa=filtro_mesa)

@reservas_bp.route('/admin/reservas/estado/<int:id>/<estado>', methods=['POST'])
@admin_required
def cambiar_estado_reserva(id, estado):
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("SELECT r.*, u.correo_electronico, u.nombre_completo FROM reservas r LEFT JOIN usuarios u ON r.correo_titular = u.correo_electronico WHERE r.id = %s", (id,))
    reserva = cursor.fetchone()
    if not reserva:
        flash("Reserva no encontrada")
        cursor.close()
        conexion.close()
        return redirect('/admin/reservas')
    cursor.execute("UPDATE reservas SET estado_reserva = %s WHERE id = %s", (estado, id))
    conexion.commit()
    cursor.close()
    conexion.close()
    if estado == 'cancelada' and reserva.get('correo_electronico'):
        usuario = {'correo_electronico': reserva['correo_electronico'], 'nombre_completo': reserva['nombre_completo']}
        enviar_email_cancelacion(reserva, usuario)
    flash("Estado actualizado")
    return redirect('/admin/reservas')

@reservas_bp.route('/admin/reservas/reasignar/<int:id>', methods=['GET', 'POST'])
@admin_required
def reasignar_mesa(id):
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    if request.method == 'POST':
        nueva_mesa_id = request.form['mesa_id']
        cursor.execute("SELECT * FROM reservas WHERE id = %s", (id,))
        reserva = cursor.fetchone()
        if not reserva:
            flash("Reserva no encontrada")
            cursor.close()
            conexion.close()
            return redirect('/admin/reservas')
        disponible = verificar_disponibilidad(reserva['fecha_reserva'], reserva['hora_reserva'], nueva_mesa_id)
        if not disponible:
            flash("La mesa seleccionada no está disponible en ese horario")
            cursor.close()
            conexion.close()
            return redirect(f'/admin/reservas/reasignar/{id}')
        cursor.execute("UPDATE reservas SET mesa_id = %s WHERE id = %s", (nueva_mesa_id, id))
        conexion.commit()
        flash("Mesa reasignada")
        cursor.close()
        conexion.close()
        return redirect('/admin/reservas')
    cursor.execute("""
        SELECT r.*, m.numero_mesa as mesa_nombre
        FROM reservas r
        JOIN mesas m ON r.mesa_id = m.id
        WHERE r.id = %s
    """, (id,))
    reserva = cursor.fetchone()
    cursor.execute("""
        SELECT id, numero_mesa FROM mesas
        WHERE esta_activo = 1
        ORDER BY numero_mesa
    """)
    mesas = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template('admin/reasignar_mesa.html', reserva=reserva, mesas=mesas)

@reservas_bp.route('/admin/reservas/calendario')
@admin_required
def calendario_reservas():
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("""
        SELECT r.fecha_reserva, r.hora_reserva, r.cantidad_personas,
               r.nombre_titular, m.numero_mesa as mesa_nombre, r.estado_reserva
        FROM reservas r
        JOIN mesas m ON r.mesa_id = m.id
        ORDER BY r.fecha_reserva, r.hora_reserva
    """)
    rows = cursor.fetchall()
    cursor.close()
    conexion.close()
    from collections import defaultdict
    grupos = defaultdict(list)
    for r in rows:
        grupos[r['fecha_reserva']].append(r)
    return render_template('admin/calendario_reservas.html', grupos=dict(grupos))
