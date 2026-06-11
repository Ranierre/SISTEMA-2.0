import os
from flask import Flask, render_template, request, redirect, url_for, flash
from models import db, Usuario, Livro, Estudante, Emprestimo, Equipamento, EmprestimoEquipamento, Impressao
from datetime import datetime

app = Flask(__name__)

DATABASE_URL = os.environ.get('DATABASE_URL', 'sqlite:///biblioteca.db')

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

app.config['SQLALCHEMY_DATABASE_URI'] = DATABASE_URL
app.config['SECRET_KEY'] = 'chave_secreta_para_flash_messages'
db.init_app(app)

with app.app_context():
    db.create_all()
    
with app.app_context():
    db.create_all()
    # Verifica se já existe algum usuário cadastrado
    if not Usuario.query.first():
        admin = Usuario(nome="Diretor Geral", login="diretor", cargo="Diretor")
        admin.set_senha("admin123") # Essa senha será salva criptografada automaticamente!
        db.session.add(admin)
        db.session.commit()
    
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['POST'])
def login():
    usuario = request.form.get('usuario')
    senha = request.form.get('senha')
    return redirect(url_for('dashboard'))

@app.route('/livros')
def listar_livros():
    livros = Livro.query.all()
    return render_template('livros.html', livros=livros)

@app.route('/livros/adicionar', methods=['POST'])
def adicionar_livro():
    novo_livro = Livro(titulo=request.form['titulo'], autor=request.form['autor'], ano=request.form['ano'])
    db.session.add(novo_livro)
    db.session.commit()
    return redirect(url_for('listar_livros'))

@app.route('/livros/editar/<int:id>', methods=['POST'])
def editar_livro(id):
    livro = Livro.query.get(id)
    livro.titulo = request.form['titulo']
    livro.autor = request.form['autor']
    livro.ano = request.form['ano']
    db.session.commit()
    return redirect(url_for('listar_livros'))

@app.route('/livros/deletar/<int:id>')
def deletar_livro(id):
    livro = Livro.query.get(id)
    db.session.delete(livro)
    db.session.commit()
    return redirect(url_for('listar_livros'))


@app.route('/emprestimos')
def listar_emprestimos():
    # Carrega livros disponíveis e estudantes para os dropdowns
    livros_disponiveis = Livro.query.filter_by(status='Disponível').all()
    estudantes = Estudante.query.all()
    # Carrega todo o histórico (ativos e devolvidos)
    historico = Emprestimo.query.order_by(Emprestimo.data_emprestimo.desc()).all()
    return render_template('emprestimos.html', livros=livros_disponiveis, estudantes=estudantes, historico=historico)

@app.route('/emprestimos/novo', methods=['POST'])
def novo_emprestimo():
    id_livro = request.form['id_livro']
    id_estudante = request.form['id_estudante']
    
    emprestimo = Emprestimo(id_livro=id_livro, id_estudante=id_estudante)
    livro = Livro.query.get(id_livro)
    livro.status = 'Emprestado'
    
    db.session.add(emprestimo)
    db.session.commit()
    return redirect(url_for('listar_emprestimos'))

@app.route('/emprestimos/devolver/<int:id>')
def devolver(id):
    emprestimo = Emprestimo.query.get(id)
    emprestimo.data_devolucao = datetime.now()
    emprestimo.livro.status = 'Disponível'
    db.session.commit()
    return redirect(url_for('listar_emprestimos'))


@app.route('/estudantes', methods=['GET', 'POST'])
def estudantes():
    if request.method == 'POST':
        # Pega os novos campos: serie e telefone
        novo = Estudante(
            nome=request.form['nome'], 
            serie=request.form['serie'], 
            telefone=request.form['telefone']
        )
        db.session.add(novo)
        db.session.commit()
    estudantes = Estudante.query.all()
    return render_template('estudantes.html', estudantes=estudantes)

@app.route('/equipamentos/<tipo>')
def listar_equipamentos(tipo):
    itens = Equipamento.query.filter_by(tipo=tipo).all()
    # Puxamos todos os estudantes para o dropdown de empréstimo
    estudantes = Estudante.query.all()
    # Histórico de empréstimos desse tipo de item
    historico = EmprestimoEquipamento.query.join(Equipamento).filter(Equipamento.tipo == tipo).all()
    
    return render_template('equipamentos.html', tipo=tipo, itens=itens, estudantes=estudantes, historico=historico)

# Rota para Adicionar Equipamento
@app.route('/equipamentos/adicionar', methods=['POST'])
def adicionar_equipamento():
    tipo = request.form['tipo']
    novo = Equipamento(
        nome=request.form['nome'],
        tipo=tipo,
        patrimonio=request.form['patrimonio']
    )
    db.session.add(novo)
    db.session.commit()
    return redirect(url_for('listar_equipamentos', tipo=tipo))

@app.route('/emprestimos/equipamento/novo', methods=['POST'])
def novo_emprestimo_equipamento():
    id_equipamento = request.form['id_equipamento']
    id_estudante = request.form['id_estudante']
    novo = EmprestimoEquipamento(id_equipamento=id_equipamento, id_estudante=id_estudante)
    equip = Equipamento.query.get(id_equipamento)
    equip.status = 'Emprestado'
    db.session.add(novo)
    db.session.commit()
    return redirect(url_for('listar_equipamentos', tipo=equip.tipo))

@app.route('/dashboard')
def dashboard():
    # 1. Busca os 3 últimos livros cadastrados
    ultimos_livros = Livro.query.order_by(Livro.id.desc()).limit(3).all()
    
    # 2. Busca todas as impressões que ainda estão 'Pendentes'
    impressoes_pendentes = Impressao.query.filter_by(status='Pendente').all()
    
    # 3. Busca os 3 últimos empréstimos realizados
    ultimos_emprestimos = Emprestimo.query.order_by(Emprestimo.id.desc()).limit(3).all()
    
    return render_template('dashboard.html', 
                           livros=ultimos_livros, 
                           impressoes=impressoes_pendentes, 
                           emprestimos=ultimos_emprestimos)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)