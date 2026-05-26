from flask import Blueprint, render_template, request, redirect, flash, session
from functools import wraps
import mysql.connector
from config import *

mesas_bp = Blueprint('mesas', __name__)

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

@mesas_bp.route('/admin/mesas')
def listar_mesas():
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("SELECT * FROM mesas ORDER BY numero_mesa")
    mesas = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template('mesas/index.html', mesas=mesas)

@mesas_bp.route('/admin/mesas/crear', methods=['GET', 'POST'])
def crear_mesa():
    if request.method == 'POST':
        numero_mesa = request.form['numero_mesa']
        capacidad = request.form['capacidad']
        conexion = get_db()
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("SELECT id FROM mesas WHERE numero_mesa = %s", (numero_mesa,))
        if cursor.fetchone():
            flash("El número de mesa ya existe")
            cursor.close()
            conexion.close()
            return render_template('mesas/crear.html')
        cursor.execute("""
            INSERT INTO mesas (numero_mesa, capacidad)
            VALUES (%s, %s)
        """, (numero_mesa, capacidad))
        conexion.commit()
        cursor.close()
        conexion.close()
        flash("Mesa creada correctamente")
        return redirect('/admin/mesas')
    return render_template('mesas/crear.html')

@mesas_bp.route('/admin/mesas/editar/<int:id>', methods=['GET', 'POST'])
def editar_mesa(id):
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    if request.method == 'POST':
        numero_mesa = request.form['numero_mesa']
        capacidad = request.form['capacidad']
        cursor.execute("SELECT id FROM mesas WHERE numero_mesa = %s AND id != %s", (numero_mesa, id))
        if cursor.fetchone():
            flash("El número de mesa ya existe")
            cursor.close()
            conexion.close()
            return redirect(f'/admin/mesas/editar/{id}')
        cursor.execute("""
            UPDATE mesas SET numero_mesa=%s, capacidad=%s
            WHERE id=%s
        """, (numero_mesa, capacidad, id))
        conexion.commit()
        flash("Mesa actualizada")
        cursor.close()
        conexion.close()
        return redirect('/admin/mesas')
    cursor.execute("SELECT * FROM mesas WHERE id = %s", (id,))
    mesa = cursor.fetchone()
    cursor.close()
    conexion.close()
    return render_template('mesas/editar.html', mesa=mesa)

@mesas_bp.route('/admin/mesas/eliminar/<int:id>', methods=['POST'])
def eliminar_mesa(id):
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("""
        SELECT COUNT(*) as total FROM reservas
        WHERE mesa_id = %s
        AND estado_reserva IN ('pendiente', 'confirmada', 'activa')
    """, (id,))
    count = cursor.fetchone()['total']
    if count > 0:
        flash("No se puede eliminar: la mesa tiene reservas activas")
        cursor.close()
        conexion.close()
        return redirect('/admin/mesas')
    cursor.execute("DELETE FROM mesas WHERE id = %s", (id,))
    conexion.commit()
    flash("Mesa eliminada")
    cursor.close()
    conexion.close()
    return redirect('/admin/mesas')

@mesas_bp.route('/admin/mesas/estado/<int:id>', methods=['POST'])
def toggle_estado_mesa(id):
    conexion = get_db()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("SELECT esta_activo FROM mesas WHERE id = %s", (id,))
    mesa = cursor.fetchone()
    if mesa:
        nuevo = 0 if mesa['esta_activo'] == 1 else 1
        cursor.execute("UPDATE mesas SET esta_activo = %s WHERE id = %s", (nuevo, id))
        conexion.commit()
        flash("Mesa activada" if nuevo == 1 else "Mesa desactivada")
    cursor.close()
    conexion.close()
    return redirect('/admin/mesas')
