from flask import Flask, render_template, request, redirect, flash, session, jsonify
import mysql.connector
import bcrypt
import requests
from config import *
from flask import send_file
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
import io

app = Flask(__name__)
app.secret_key = 'clave_secreta'
TOKEN_APISPERU = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJlbWFpbCI6ImkyNTEyMzUwQGNvbnRpbmVudGFsLmVkdS5wZSJ9.3e1GKm2ju3N70ek63Tokegbw9XQr16Pgw-o7bH2BWFY"

from routes_mesas import mesas_bp
from routes_reservas import reservas_bp
app.register_blueprint(mesas_bp)
app.register_blueprint(reservas_bp)


from functools import wraps

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'usuario_id' not in session:
            flash("Debes iniciar sesión primero")
            return redirect('/login')
        return f(*args, **kwargs)
    return decorated_function


#CONEXION
def get_db_connection():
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



#RUTA LISTAR CLIENTES
@app.route('/clientes')
@login_required
@admin_required
def listar_clientes():
    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True)
    cursor.execute("SELECT * FROM clientes WHERE estado = 1")
    clientes = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template('clientes/listar.html', clientes=clientes)


# RUTA FORMULARIO
@app.route('/clientes/crear')
@login_required
@admin_required
def form_crear_cliente():
    return render_template('clientes/crear.html')


# GUARDAR CLIENTE
@app.route('/clientes/crear', methods=['POST'])
@login_required
@admin_required
def crear_cliente():

    nombre = request.form['nombre']
    apellido = request.form['apellido']
    telefono = request.form['telefono'] or None
    correo = request.form['correo'] or None
    dni = request.form['dni'] or None
    direccion = request.form['direccion']

    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True, buffered=True)

    cursor.execute("""
        SELECT * FROM clientes
        WHERE correo = %s OR telefono = %s OR dni = %s
    """, (correo, telefono, dni))

    cliente_existente = cursor.fetchone()

    if cliente_existente:
        flash("⚠️ Cliente ya registrado")
        cursor.close()
        conexion.close()
        return redirect('/clientes/crear')

    cursor = conexion.cursor()

    cursor.execute("""
        INSERT INTO clientes
        (nombre, apellido, telefono, correo, dni, direccion)
        VALUES (%s,%s,%s,%s,%s,%s)
    """, (
        nombre,
        apellido,
        telefono,
        correo,
        dni,
        direccion
    ))

    conexion.commit()

    cursor.close()
    conexion.close()

    flash("✅ Cliente creado correctamente")
    return redirect('/clientes')

#ruta editar
# FORM EDITAR
@app.route('/clientes/editar/<int:id>')
@login_required
@admin_required
def form_editar_cliente(id):

    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("SELECT * FROM clientes WHERE id=%s", (id,))
    cliente = cursor.fetchone()

    cursor.close()
    conexion.close()

    return render_template('clientes/editar.html', cliente=cliente)


# GUARDAR EDICION
@app.route('/clientes/editar/<int:id>', methods=['POST'])
@login_required
@admin_required
def actualizar_cliente(id):

    nombre = request.form['nombre']
    apellido = request.form['apellido']
    telefono = request.form['telefono']
    correo = request.form['correo']
    dni = request.form['dni']
    direccion = request.form['direccion']

    conexion = get_db_connection()
    cursor = conexion.cursor()

    cursor.execute("""
        UPDATE clientes
        SET nombre=%s,
            apellido=%s,
            telefono=%s,
            correo=%s,
            dni=%s,
            direccion=%s
        WHERE id=%s
    """, (
        nombre,
        apellido,
        telefono,
        correo,
        dni,
        direccion,
        id
    ))

    conexion.commit()

    cursor.close()
    conexion.close()

    flash("Cliente actualizado")
    return redirect('/clientes')

#RUTA ELIMINAR
@app.route('/clientes/eliminar/<int:id>')
@login_required
@admin_required
def eliminar_cliente(id):
    conexion = get_db_connection()
    cursor = conexion.cursor()

    sql = "UPDATE clientes SET estado = 0 WHERE id = %s"
    cursor.execute(sql, (id,))
    conexion.commit()

    print("FILAS AFECTADAS:", cursor.rowcount)

    cursor.close()
    conexion.close()

    flash("🗑️ Cliente eliminado correctamente")
    return redirect('/clientes')

#RUTA MENU  
@app.route('/menu')
@login_required
def menu():

    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("""
    SELECT p.*, c.nombre AS categoria
    FROM platos p
    JOIN categorias c
    ON p.categoria_id = c.id
    WHERE p.esta_disponible = 1
    ORDER BY c.id, p.orden_visual
    """)

    platos = cursor.fetchall()

    cursor.execute("""
    SELECT *
    FROM categorias
    ORDER BY id
    """)

    categorias = cursor.fetchall()

    cursor.close()
    conexion.close()

    return render_template(
        'menu.html',
        platos=platos,
        categorias=categorias
    )

#AGREGAR AL CARRITO
@app.route('/carrito/agregar/<int:id>')
@login_required
def agregar_carrito(id):

    if 'carrito' not in session:
        session['carrito'] = []

    session['carrito'].append(id)
    session.modified = True

    flash("✔️ Agregado al carrito")
    return redirect('/menu')

#CARRITO
@app.route('/carrito')
@login_required
def ver_carrito():

    carrito = session.get('carrito', [])
    if not carrito:
        return render_template('carrito.html', platos=[], total=0)
    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True)
    # contar cantidades
    cantidades = {}
    for id_plato in carrito:
        cantidades[id_plato] = cantidades.get(id_plato, 0) + 1
    ids = tuple(cantidades.keys())
    if len(ids) == 1:
        query = "SELECT * FROM platos WHERE id = %s"
        cursor.execute(query, (ids[0],))
    else:
        format_strings = ','.join(['%s'] * len(ids))
        query = f"SELECT * FROM platos WHERE id IN ({format_strings})"
        cursor.execute(query, ids)
    platos = cursor.fetchall()
    total = 0
    for p in platos:
        p['cantidad'] = cantidades[p['id']]
        p['subtotal'] = p['cantidad'] * float(p['precio'])
        total += p['subtotal']
    cursor.close()
    conexion.close()
    return render_template('carrito.html', platos=platos, total=total)

#ELIMINAR ITEM DEL CARRITO
@app.route('/carrito/eliminar/<int:id>')
@login_required
def eliminar_item(id):

    carrito = session.get('carrito', [])

    if id in carrito:
        carrito.remove(id)

    session['carrito'] = carrito
    session.modified = True

    return redirect('/carrito')

@app.route('/carrito/aumentar/<int:id>')
@login_required
def aumentar_carrito(id):
    carrito = session.get('carrito', [])
    cantidad_actual = carrito.count(id)
    if cantidad_actual >= 10:
        flash("Máximo 10 unidades por producto")
        return redirect('/carrito')
    carrito.append(id)
    session['carrito'] = carrito
    session.modified = True

    return redirect('/carrito')

@app.route('/carrito/disminuir/<int:id>')
@login_required
def disminuir_carrito(id):

    carrito = session.get('carrito', [])

    if id in carrito:
        carrito.remove(id)

    session['carrito'] = carrito
    session.modified = True

    return redirect('/carrito')

#RUTA CONFIRMAR PEDIDO
@app.route('/pedido/confirmar', methods=['GET', 'POST'])
@login_required
def confirmar_pedido():

    carrito = session.get('carrito', [])

    if not carrito:
        flash("El carrito está vacío")
        return redirect('/carrito')

    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True)

    cantidades = {}

    for id_plato in carrito:
        cantidades[id_plato] = cantidades.get(id_plato, 0) + 1

    ids = tuple(cantidades.keys())

    format_strings = ','.join(['%s'] * len(ids))
    query = f"SELECT * FROM platos WHERE id IN ({format_strings})"
    cursor.execute(query, ids)

    platos = cursor.fetchall()

    subtotal = 0

    for p in platos:
        cantidad = cantidades[p['id']]
        subtotal += cantidad * float(p['precio'])

    if request.method == 'GET':

        cursor.execute("SELECT * FROM departamentos ORDER BY nombre")
        departamentos = cursor.fetchall()

        cursor.close()
        conexion.close()

        return render_template(
            'confirmar_pedido.html',
            platos=platos,
            cantidades=cantidades,
            subtotal=subtotal,
            departamentos=departamentos
        )

    # POST
    tipo_entrega = request.form['tipo_entrega']

    departamento_id = request.form.get('departamento_id') or None
    provincia_id = request.form.get('provincia_id') or None
    distrito_id = request.form.get('distrito_id') or None

    metodo_pago = request.form['metodo_pago']
    tipo_comprobante = request.form['tipo_comprobante']
    dni = request.form.get('dni')
    nombre_cliente = request.form.get('nombre_cliente')
    direccion = request.form.get('direccion')

    # si es local limpiar todo
    if tipo_entrega == 'local':
        departamento_id = None
        provincia_id = None
        distrito_id = None
        direccion = None

    # validar delivery
    if tipo_entrega == 'delivery':
        if not departamento_id or not provincia_id or not distrito_id or not direccion:
            flash("Complete ubicación delivery")
            return redirect('/pedido/confirmar')

    # costo
    costo_delivery = 0

    if tipo_entrega == 'delivery':
        costo_delivery = 5

    total = subtotal + costo_delivery

    print("DEP:", departamento_id)
    print("PROV:", provincia_id)
    print("DIST:", distrito_id)

    cursor.execute("""
    SELECT id
    FROM clientes
    WHERE usuario_id = %s
    """, (session['usuario_id'],))

    cliente = cursor.fetchone()
    if cliente and nombre_cliente:

        if tipo_comprobante == "boleta":

            cursor.execute("""
                UPDATE clientes
                SET nombre = %s,
                    dni = %s
                WHERE id = %s
            """, (
                nombre_cliente,
                dni,
                cliente['id']
            ))

        else:

            cursor.execute("""
                UPDATE clientes
                SET nombre = %s,
                    dni = %s
                WHERE id = %s
            """, (
                nombre_cliente,
                dni,
                cliente['id']
            ))
        
    cursor.execute("""
    INSERT INTO pedidos
    (
    usuario_id,
    cliente_id,
    tipo_entrega,
    departamento_id,
    provincia_id,
    distrito_id,
    direccion_entrega,
    subtotal,
    costo_delivery,
    total_pagar,
    metodo_pago,
    tipo_comprobante,
    estado_pedido,
    observaciones
    )
    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (

    session['usuario_id'],
    cliente['id'] if cliente else None,
    tipo_entrega,
    departamento_id,
    provincia_id,
    distrito_id,
    direccion,
    subtotal,
    costo_delivery,
    total,
    metodo_pago,
    tipo_comprobante,
    'pendiente',
    dni

    ))

    pedido_id = cursor.lastrowid

    for p in platos:

        cantidad = cantidades[p['id']]

        cursor.execute("""
            INSERT INTO detalle_pedido_platos
            (pedido_id, plato_id, cantidad, precio_unitario)
            VALUES (%s,%s,%s,%s)
        """, (
            pedido_id,
            p['id'],
            cantidad,
            p['precio']
        ))

    conexion.commit()
    cursor.close()
    conexion.close()

    session['carrito'] = []
    session.modified = True

    flash("Pedido generado correctamente")
    return redirect(f'/boleta/{pedido_id}')


#RUTA LOGIN
@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':
        correo = request.form['correo']
        password = request.form['password']

        conexion = get_db_connection()
        cursor = conexion.cursor(dictionary=True)

        cursor.execute("SELECT * FROM usuarios WHERE correo_electronico = %s", (correo,))
        user = cursor.fetchone()

        cursor.close()
        conexion.close()

        
        if user and bcrypt.checkpw(password.encode('utf-8'), user['contrasena'].encode('utf-8')):

            session['usuario_id'] = user['id']
            session['usuario_nombre'] = user['nombre_completo']
            session['usuario_rol'] = user['rol']   

            flash("Bienvenido " + user['nombre_completo'])

            # REDIRECCIÓN SEGÚN ROL
            if user['rol'] == 'admin':
                return redirect('/admin')
            else:
                return redirect('/menu')

        flash("Credenciales incorrectas")
        return redirect('/login')

    return render_template('login.html')

#RUTA LOGOUT
@app.route('/logout')
def logout():
    session.clear()
    flash("Sesión cerrada")
    return redirect('/login')

#RUTA ADMIN
@app.route('/admin')
@login_required
@admin_required
def admin_panel():

    if session.get('usuario_rol') != 'admin':
        flash("No tienes permisos")
        return redirect('/menu')

    return render_template('admin/index.html')

#RUTA ADMIN PEDIDOS
@app.route('/admin/pedidos')
@login_required
@admin_required
def admin_pedidos():

    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("""
        SELECT p.*, u.nombre_completo
        FROM pedidos p
        LEFT JOIN usuarios u ON p.usuario_id = u.id
        ORDER BY p.fecha_creacion DESC
    """)

    pedidos = cursor.fetchall()

    cursor.close()
    conexion.close()

    return render_template('admin/pedidos.html', pedidos=pedidos)

#RUTA VER DETALLE DE PEDIDO
@app.route('/admin/pedidos/<int:id>')
@login_required
@admin_required
def ver_pedido(id):

    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True)

    # pedido
    cursor.execute("""
        SELECT p.*, u.nombre_completo
        FROM pedidos p
        LEFT JOIN usuarios u ON p.usuario_id = u.id
        WHERE p.id = %s
    """, (id,))
    pedido = cursor.fetchone()

    # detalles platos
    cursor.execute("""
        SELECT d.*, pl.nombre
        FROM detalle_pedido_platos d
        JOIN platos pl ON d.plato_id = pl.id
        WHERE d.pedido_id = %s
    """, (id,))
    detalles = cursor.fetchall()

    cursor.close()
    conexion.close()

    return render_template('admin/pedido_detalle.html',
                         pedido=pedido,
                         detalles=detalles)

#RUTA CAMBIAR ESTADO DE PEDIDO
@app.route('/admin/pedidos/estado/<int:id>/<estado>')
@login_required
@admin_required
def cambiar_estado(id, estado):

    conexion = get_db_connection()
    cursor = conexion.cursor()

    cursor.execute("""
        UPDATE pedidos
        SET estado_pedido = %s
        WHERE id = %s
    """, (estado, id))

    conexion.commit()
    cursor.close()
    conexion.close()

    flash("Estado actualizado correctamente")
    return redirect('/admin/pedidos')

#RUTA DASHBOARD
@app.route('/admin/dashboard')
@login_required
@admin_required
def admin_dashboard():

    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True)

    # Total pedidos
    cursor.execute("SELECT COUNT(*) AS total FROM pedidos")
    total_pedidos = cursor.fetchone()['total']

    # Pedidos pendientes
    cursor.execute("SELECT COUNT(*) AS total FROM pedidos WHERE estado_pedido = 'pendiente'")
    pendientes = cursor.fetchone()['total']

    # Ingresos totales
    cursor.execute("SELECT SUM(total_pagar) AS total FROM pedidos")
    ingresos = cursor.fetchone()['total'] or 0

    # Últimos pedidos
    cursor.execute("""
        SELECT p.*, u.nombre_completo
        FROM pedidos p
        LEFT JOIN usuarios u ON p.usuario_id = u.id
        ORDER BY p.fecha_creacion DESC
        LIMIT 5
    """)
    ultimos = cursor.fetchall()

    cursor.close()
    conexion.close()

    return render_template(
        'admin/dashboard.html',
        total_pedidos=total_pedidos,
        pendientes=pendientes,
        ingresos=ingresos,
        ultimos=ultimos
    )

#RUTA REGISTRAR
@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':

        nombre_completo = request.form['nombre_completo']
        correo = request.form['correo']
        telefono = request.form['telefono']
        password = request.form['password']
        confirmar_password = request.form['confirmar_password']

        # Validar contraseñas
        if password != confirmar_password:
            flash("Las contraseñas no coinciden")
            return redirect('/register')

        # Validar teléfono
        if not telefono.isdigit():
            flash("El teléfono solo debe contener números")
            return redirect('/register')

        if len(telefono) != 9:
            flash("El teléfono debe tener 9 dígitos")
            return redirect('/register')

        conexion = get_db_connection()
        cursor = conexion.cursor(dictionary=True)

        # Verificar correo existente
        cursor.execute(
            "SELECT * FROM usuarios WHERE correo_electronico = %s",
            (correo,)
        )
        user = cursor.fetchone()

        if user:
            cursor.close()
            conexion.close()

            flash("El correo ya está registrado")
            return redirect('/register')

        # Encriptar contraseña
        hashed = bcrypt.hashpw(
            password.encode('utf-8'),
            bcrypt.gensalt()
        )

        # Crear usuario
        cursor.execute("""
            INSERT INTO usuarios
            (
                nombre_completo,
                correo_electronico,
                numero_telefono,
                contrasena,
                rol
            )
            VALUES (%s,%s,%s,%s,%s)
        """,
        (
            nombre_completo,
            correo,
            telefono,
            hashed,
            'cliente'
        ))

        usuario_id = cursor.lastrowid

        # Crear cliente relacionado
        cursor.execute("""
            INSERT INTO clientes
            (
                nombre,
                apellido,
                telefono,
                correo,
                usuario_id,
                estado
            )
            VALUES (%s,%s,%s,%s,%s,%s)
        """,
        (
            nombre_completo,
            '',
            telefono,
            correo,
            usuario_id,
            1
        ))

        conexion.commit()

        cursor.close()
        conexion.close()

        flash("Registro exitoso, ahora inicia sesión")
        return redirect('/login')

    return render_template('register.html')


@app.route('/api/dni/<dni>')
def consultar_dni(dni):

    url = f"https://dniruc.apisperu.com/api/v1/dni/{dni}?token={TOKEN_APISPERU}"

    try:
        respuesta = requests.get(url)
        data = respuesta.json()
        return jsonify(data)

    except Exception as e:
        return jsonify({
            "success": False,
            "mensaje": str(e)
        })

#RUTA RUC
@app.route('/api/ruc/<ruc>')
def consultar_ruc(ruc):

    url = f"https://dniruc.apisperu.com/api/v1/ruc/{ruc}?token={TOKEN_APISPERU}"

    try:
        respuesta = requests.get(url)
        data = respuesta.json()
        return jsonify(data)

    except Exception as e:
        return jsonify({
            "error": True,
            "mensaje": str(e)
        })

@app.route('/api/provincias/<int:departamento_id>')
@login_required
def api_provincias(departamento_id):

    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("""
        SELECT id, nombre
        FROM provincias
        WHERE departamento_id = %s
        ORDER BY nombre
    """, (departamento_id,))

    datos = cursor.fetchall()

    cursor.close()
    conexion.close()

    return jsonify(datos)

#RUTA DISTRITOS
@app.route('/api/distritos/<int:provincia_id>')
@login_required
def api_distritos(provincia_id):

    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("""
        SELECT id, nombre
        FROM distritos
        WHERE provincia_id = %s
        ORDER BY nombre
    """, (provincia_id,))

    datos = cursor.fetchall()

    cursor.close()
    conexion.close()

    return jsonify(datos)

@app.route('/boleta/<int:pedido_id>')
@login_required
def ver_boleta(pedido_id):

    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True)

    # Pedido principal
    cursor.execute("""
        SELECT p.*, u.nombre_completo
        FROM pedidos p
        LEFT JOIN usuarios u ON p.usuario_id = u.id
        WHERE p.id = %s
    """, (pedido_id,))
    
    pedido = cursor.fetchone()

    # Detalles
    cursor.execute("""
        SELECT d.*, pl.nombre
        FROM detalle_pedido_platos d
        JOIN platos pl ON d.plato_id = pl.id
        WHERE d.pedido_id = %s
    """, (pedido_id,))
    
    detalles = cursor.fetchall()

    cursor.close()
    conexion.close()

    return render_template(
        'boleta.html',
        pedido=pedido,
        detalles=detalles
    )

#RUTA COCINA
from datetime import datetime

@app.route('/cocina')
@login_required
@admin_required
def cocina():

    conexion = get_db_connection()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("""
        SELECT *
        FROM pedidos
        WHERE estado_pedido IN ('pendiente','preparando')
        ORDER BY fecha_creacion ASC
    """)

    pedidos = cursor.fetchall()

    ahora = datetime.now()

    for p in pedidos:

        # calcular minutos
        diferencia = ahora - p['fecha_creacion']
        p['minutos'] = int(diferencia.total_seconds() / 60)

        # items
        cursor.execute("""
            SELECT d.*, pl.nombre
            FROM detalle_pedido_platos d
            JOIN platos pl ON d.plato_id = pl.id
            WHERE d.pedido_id = %s
        """, (p['id'],))

        p['items'] = cursor.fetchall()

    cursor.close()
    conexion.close()

    return render_template(
        'cocina/index.html',
        pedidos=pedidos
    )


@app.route('/cocina/item/<int:id>/<estado>')
@login_required
@admin_required
def cambiar_estado_item(id, estado):

    conexion = get_db_connection()
    cursor = conexion.cursor()

    cursor.execute("""
        UPDATE detalle_pedido_platos
        SET estado_item = %s
        WHERE id = %s
    """, (estado, id))

    conexion.commit()
    cursor.close()
    conexion.close()

    return redirect('/cocina')


@app.route('/cocina/finalizar/<int:id>')
@login_required
@admin_required
def finalizar_pedido_cocina(id):

    conexion = get_db_connection()
    cursor = conexion.cursor()

    cursor.execute("""
        UPDATE pedidos
        SET estado_pedido = 'terminado'
        WHERE id = %s
    """, (id,))

    conexion.commit()
    cursor.close()
    conexion.close()

    flash("Pedido finalizado")
    return redirect('/cocina')

if __name__ == '__main__':
    app.run(debug=True)