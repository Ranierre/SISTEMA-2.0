import os
from flask import Flask, render_template, request, redirect, url_for, flash, session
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
        
        
import os
from flask import Flask, render_template, request, redirect, url_for, flash, session
from models import db, Usuario, Livro, Estudante, Emprestimo, Equipamento, EmprestimoEquipamento, Impressao
from datetime import datetime

# ... (Mantenha as configurações do app e o bloco with app.app_context() que já funcionam) ...

# ------------------------------------
# ROTA DE LOGIN REAL
# ------------------------------------
@app.route('/login', methods=['POST'])
def login():
    login_input = request.form.get('usuario')
    senha_input = request.form.get('senha')
    
    usuario = Usuario.query.filter_by(login=login_input).first()
    
    if usuario and usuario.verificar_senha(senha_input):
        # Cria a sessão no navegador do usuário
        session['usuario_id'] = usuario.id
        session['usuario_nome'] = usuario.nome
        session['usuario_cargo'] = usuario.cargo
        flash(f'Bem-vindo, {usuario.nome}!', 'success')
        return redirect(url_for('dashboard'))
    else:
        flash('Usuário ou senha incorretos.', 'danger')
        return redirect(url_for('index'))

# ------------------------------------
# ROTA DE LOGOUT (Voltar para o Login)
# ------------------------------------
@app.route('/logout')
def logout():
    session.clear() # Limpa toda a sessão
    return redirect(url_for('index'))

# ------------------------------------
# DASHBOARD PROTEGIDO
# ------------------------------------
@app.route('/dashboard')
def dashboard():
    if 'usuario_id' not in session:
        return redirect(url_for('index')) # Bloqueia acesso sem login
        
    ultimos_livros = Livro.query.order_by(Livro.id.desc()).limit(3).all()
    impressoes = Impressao.query.filter_by(status='Pendente').all()
    ultimos_emprestimos = Emprestimo.query.order_by(Emprestimo.id.desc()).limit(3).all()
    return render_template('dashboard.html', livros=ultimos_livros, impressoes=impressoes, emprestimos=ultimos_emprestimos)

# ------------------------------------
# ÁREA EXCLUSIVA DO DIRETOR (RELATÓRIOS E USUÁRIOS)
# ------------------------------------
@app.route('/diretor')
def area_diretor():
    # Segurança Maxima: Só entra se estiver logado E for Diretor
    if 'usuario_id' not in session or session.get('usuario_cargo') != 'Diretor':
        flash('Acesso restrito ao Diretor.', 'danger')
        return redirect(url_for('dashboard'))
        
    usuarios = Usuario.query.all()
    
    # Coleta dados para os Relatórios/Auditoria
    contagem_atividades = []
    for u in usuarios:
        cadastros_livros = Livro.query.filter_by(id_usuario_cadastro=u.id).count()
        emprestimos_livros = Emprestimo.query.filter_by(id_usuario_operacao=u.id).count()
        emprestimos_equip = EmprestimoEquipamento.query.filter_by(id_usuario_operacao=u.id).count()
        impressoes_feitas = Impressao.query.filter_by(id_usuario_operacao=u.id).count()
        
        contagem_atividades.append({
            'usuario': u,
            'livros': cadastros_livros,
            'emprestimos': emprestimos_livros + db.session.query(EmprestimoEquipamento).filter_by(id_usuario_operacao=u.id).count(),
            'impressoes': impressoes_feitas
        })

    return render_template('diretor.html', atividades=contagem_atividades, usuarios=usuarios)

# ------------------------------------
# DIRETOR: CRIAR NOVO USUÁRIO OPERADOR
# ------------------------------------
@app.route('/diretor/usuario/novo', methods=['POST'])
def novo_usuario():
    if 'usuario_id' not in session or session.get('usuario_cargo') != 'Diretor':
        return redirect(url_for('dashboard'))
        
    nome = request.form.get('nome')
    login_user = request.form.get('login')
    senha = request.form.get('senha')
    cargo = request.form.get('cargo')
    
    # Verifica se o login já existe
    if Usuario.query.filter_by(login=login_user).first():
        flash('Este login já está em uso.', 'danger')
    else:
        novo = Usuario(nome=nome, login=login_user, cargo=cargo)
        novo.set_senha(senha) # Salva criptografado!
        db.session.add(novo)
        db.session.commit()
        flash('Usuário criado com sucesso!', 'success')
        
    return redirect(url_for('area_diretor'))

# ------------------------------------
# DIRETOR: EXCLUIR USUÁRIO OPERADOR
# ------------------------------------
@app.route('/diretor/usuario/excluir/<int:id>', methods=['POST'])
def excluir_usuario(id):
    if 'usuario_id' not in session or session.get('usuario_cargo') != 'Diretor':
        return redirect(url_for('dashboard'))
        
    user = Usuario.query.get(id)
    if user and user.cargo != 'Diretor': # Evita que o diretor se autoexclua
        db.session.delete(user)
        db.session.commit()
        flash('Usuário excluído.', 'success')
    return redirect(url_for('area_diretor'))

# ------------------------------------
# DASHBOARD DIRECIONADO E PROTEGIDO
# ------------------------------------
@app.route('/dashboard')
def dashboard():
    if 'usuario_id' not in session:
        flash('Por favor, faça login para acessar o sistema.', 'warning')
        return redirect(url_for('index'))
    
    # Se quem estiver logado for o Diretor, redireciona para o portal exclusivo dele
    if session.get('usuario_cargo') == 'Diretor':
        return redirect(url_for('portal_diretor'))
        
    # Caso contrário, carrega o painel normal do Operador/Bibliotecário
    ultimos_livros = Livro.query.order_by(Livro.id.desc()).limit(3).all()
    impressoes = Impressao.query.filter_by(status='Pendente').all()
    ultimos_emprestimos = Emprestimo.query.order_by(Emprestimo.id.desc()).limit(3).all()
    
    return render_template('dashboard.html', livros=ultimos_livros, impressoes=impressoes, emprestimos=ultimos_emprestimos)

# ------------------------------------
# 📊 PORTAL EXCLUSIVO DO DIRETOR
# ------------------------------------
@app.route('/portal_diretor')
def portal_diretor():
    # Segurança Máxima: Se tentar entrar digitando a URL e não for Diretor, é barrado
    if 'usuario_id' not in session or session.get('usuario_cargo') != 'Diretor':
        flash('Acesso restrito à diretoria.', 'danger')
        return redirect(url_for('dashboard'))
        
    # Coleta todos os funcionários para listagem e gerenciamento
    usuarios = Usuario.query.all()
    
    # Gerando dados para os Relatórios de Auditoria (Quantidade de ações por funcionário)
    relatorio_atividades = []
    for u in usuarios:
        livros_cadastrados = Livro.query.filter_by(id_usuario_cadastro=u.id).count()
        emprestimos_livros = Emprestimo.query.filter_by(id_usuario_operacao=u.id).count()
        emprestimos_equip = EmprestimoEquipamento.query.filter_by(id_usuario_operacao=u.id).count()
        impressoes_gerenciadas = Impressao.query.filter_by(id_usuario_operacao=u.id).count()
        
        relatorio_atividades.append({
            'usuario': u,
            'livros': livros_cadastrados,
            'emprestimos': emprestimos_livros + emprestimos_equip,
            'impressoes': impressoes_gerenciadas
        })

    # Coleta dados gerais da escola para o painel de relatórios do Diretor
    total_livros = Livro.query.count()
    total_estudantes = Estudante.query.count()
    total_impressoes = Impressao.query.count()

    return render_template('portal_diretor.html', 
                           atividades=relatorio_atividades, 
                           usuarios=usuarios,
                           total_livros=total_livros,
                           total_estudantes=total_estudantes,
                           total_impressoes=total_impressoes)

    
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