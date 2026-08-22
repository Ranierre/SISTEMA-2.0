import os
import json
import csv
from flask import Flask, render_template, request, redirect, url_for, flash, session, Response
from models import db, Escola, Usuario, Livro, Estudante, Emprestimo, Equipamento, EmprestimoEquipamento, Impressao
from datetime import datetime
import io
import re
import pdfplumber
try:
    import webview
except ImportError:
    webview = None
import threading


app = Flask(__name__)

def iniciar_servidor():
    # Roda o Flask em background em uma porta local
    app.run(port=5000)

if __name__ == '__main__':
    # 1. Inicia o Flask em uma thread separada para uso local no seu PC
    t = threading.Thread(target=iniciar_servidor)
    t.daemon = True
    t.start()
    
    # 2. Abre a janela do aplicativo apenas se o webview estiver disponível (no seu PC)
    if webview:
        webview.create_window(
            'SISTEMA DE GERENCIAMENTO DE BIBLIOTECA',
            'http://127.0.0.1:5000',
            width=1280,
            height=800
        )
        webview.start()
    else:
        # Se estiver no Render, ele apenas mantém o servidor rodando em background
        t.join()

DATABASE_URL = os.environ.get('DATABASE_URL', 'sqlite:///biblioteca.db')

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

app.config['SQLALCHEMY_DATABASE_URI'] = DATABASE_URL
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'pool_pre_ping': True}
app.config['SECRET_KEY'] = 'chave_secreta_para_flash_messages'
db.init_app(app)

with app.app_context():
    db.create_all()
    
    # Cria a Escola Matriz se não existir
    escola_matriz = Escola.query.first()
    if not escola_matriz:
        escola_matriz = Escola(nome="Sistema Base", cnpj="000")
        db.session.add(escola_matriz)
        db.session.commit()
        
    # Garante que VOCÊ existe e tem o poder supremo
    admin_master = Usuario.query.filter_by(login='saimon.master').first()
    
    if not admin_master:
        # Se não existe, cria do zero
        admin_master = Usuario(
            nome="Saimon Brito", 
            login="saimon.master", 
            cargo="SuperAdmin", 
            escola_id=escola_matriz.id
        )
        admin_master.set_senha("mestre123")
        db.session.add(admin_master)
    else:
        # Se já existia de um teste anterior, corrige o cargo à força
        admin_master.cargo = "SuperAdmin"
        admin_master.set_senha("mestre123") # Adicione esta linha!
        
    db.session.commit()

# ------------------------------------
# ROTA DE LOGIN REAL (MULTI-TENANT)
# ------------------------------------
@app.route('/login', methods=['POST'])
def login():
    # 1. Pega os dados e usa o .strip() de forma segura para matar espaços falsos
    login_input = request.form.get('usuario', '').strip()
    senha_input = request.form.get('senha', '').strip()
    
    # 2. Busca o usuário no banco
    usuario = Usuario.query.filter_by(login=login_input).first()
    
    # 3. SORO DA VERDADE: Separa os erros para sabermos onde está falhando
    if not usuario:
        flash(f'Erro: O login "{login_input}" não existe no sistema!', 'danger')
        return redirect(url_for('index'))
        
    if not usuario.verificar_senha(senha_input):
        flash('Erro: A senha está incorreta!', 'danger')
        return redirect(url_for('index'))
        
    # 4. Verifica bloqueio de inadimplência da escola (Ignora se for SuperAdmin)
    if usuario.cargo != 'SuperAdmin':
        escola = Escola.query.get(usuario.escola_id)
        if escola and escola.status == 'Bloqueada':
            flash('O acesso desta instituição está temporariamente suspenso.', 'danger')
            return redirect(url_for('index'))
            
    # 5. Passou em todas as validações? Monta a sessão!
    session['usuario_id'] = usuario.id
    session['usuario_nome'] = usuario.nome
    session['usuario_cargo'] = usuario.cargo
    session['escola_id'] = usuario.escola_id 
    
    flash(f'Bem-vindo, {usuario.nome}!', 'success')
    
    # 6. CATRACA INTELIGENTE: Redirecionamento por cargo
    if usuario.cargo == 'SuperAdmin':
        return redirect(url_for('superadmin'))
    elif usuario.cargo == 'Diretor':
        return redirect(url_for('portal_diretor'))
    else:
        return redirect(url_for('dashboard'))

# ------------------------------------
# ROTA DE LOGOUT (Voltar para o Login)
# ------------------------------------
@app.route('/logout')
def logout():
    session.clear() # Limpa toda a sessão
    return redirect(url_for('index'))


# ------------------------------------
# DASHBOARD DIRECIONADO E PROTEGIDO
# ------------------------------------
@app.route('/dashboard')
def dashboard():
    if 'usuario_id' not in session:
        flash('Por favor, faça login para acessar o sistema.', 'warning')
        return redirect(url_for('index'))
    # Se for SuperAdmin, joga pro painel Master
    if session.get('usuario_cargo') == 'SuperAdmin':
        return redirect(url_for('superadmin'))    
    # Se for Diretor, joga pro painel dele
    if session.get('usuario_cargo') == 'Diretor':
        return redirect(url_for('portal_diretor'))  
          
    # Caso contrário, carrega o painel normal do Operador/Bibliotecário
    id_escola = session['escola_id']
    ultimos_livros = Livro.query.filter_by(escola_id=id_escola).order_by(Livro.id.desc()).limit(3).all()
    impressoes_pendentes = Impressao.query.filter_by(escola_id=session['escola_id'], status='Pendente').all()
    ultimos_emprestimos = Emprestimo.query.join(Livro).filter(Livro.escola_id == id_escola).order_by(Emprestimo.id.desc()).limit(3).all()
    
    return render_template('dashboard.html', 
                    livros=ultimos_livros, 
                    impressoes=impressoes_pendentes, 
                    emprestimos=ultimos_emprestimos)
import csv
import os

# ------------------------------------
# 4. PORTAL EXCLUSIVO DO DIRETOR (Via PostgreSQL)
# ------------------------------------
@app.route('/portal_diretor')
def portal_diretor():
    if 'usuario_id' not in session or session.get('usuario_cargo') != 'Diretor':
        flash('Acesso restrito à diretoria.', 'danger')
        return redirect(url_for('dashboard'))

    # Puxa os usuários desta escola
    usuarios = Usuario.query.filter_by(escola_id=session['escola_id']).all()
    
    # Busca todos os livros desta escola no Banco de Dados de uma vez
    todos_livros = Livro.query.filter_by(escola_id=session['escola_id']).all()
    total_livros_escola = len(todos_livros)
    
    # Puxa todas as impressões da escola (Pendentes e Concluídas)
    todas_impressoes = Impressao.query.filter_by(escola_id=session['escola_id']).all()
    
    total_solicitacoes_escola = len(todas_impressoes)
    # Soma a quantidade de folhas de todos os pedidos
    total_folhas_escola = sum(imp.quantidade_final for imp in todas_impressoes if imp.quantidade_final)

    relatorio_atividades = []
    for u in usuarios:
        # Filtra livros
        qtd_livros = sum(1 for livro in todos_livros if str(livro.id_usuario_cadastro) == str(u.id))
        
        # Filtra impressões feitas por ESTE funcionário
        impressoes_usuario = [imp for imp in todas_impressoes if str(imp.id_usuario_operacao) == str(u.id)]
        qtd_solicitacoes_usuario = len(impressoes_usuario)
        qtd_folhas_usuario = sum(imp.quantidade_final for imp in impressoes_usuario if imp.quantidade_final)

        relatorio_atividades.append({
            'usuario': u,
            'livros': qtd_livros,
            'emprestimos': 0,
            'impressoes_solicitacoes': qtd_solicitacoes_usuario,
            'impressoes_folhas': qtd_folhas_usuario
        })

    # Coleta de estudantes
    total_estudantes = Estudante.query.count() 

    return render_template('portal_diretor.html', 
                           atividades=relatorio_atividades, 
                           usuarios=usuarios,
                           total_livros=total_livros_escola,
                           total_estudantes=total_estudantes,
                           total_solicitacoes_impressoes=total_solicitacoes_escola,
                           total_folhas_impressas=total_folhas_escola)
    
@app.route('/')
def index():
    return render_template('index.html')

# -------------------------------------------------------------
# BACKUP DA ESCOLA (PAINEL SUPER ADMIN) - EXPORTAÇÃO JSON
# -------------------------------------------------------------
@app.route('/superadmin/escola/backup/<int:escola_id>')
def superadmin_backup_escola(escola_id):
    # Dica de segurança: Aqui você pode colocar a sua verificação 
    # para garantir que só o Super Admin acesse essa rota.
    # Exemplo: se 'admin_id' not in session: return redirect(...)

    # Busca todos os estudantes vinculados ao ID dessa escola
    estudantes = Estudante.query.filter_by(escola_id=escola_id).all()
    
    # Monta a estrutura do backup em JSON
    dados_backup = {
        "escola_id": escola_id,
        "total_alunos": len(estudantes),
        "alunos": [
            {
                "id": est.id,
                "matricula": est.matricula or "",
                "nome": est.nome,
                "serie": est.serie or "",
                "telefone": est.telefone or ""
            }
            for est in estudantes
        ]
    }
    
    # Converte os dados para o formato JSON com acentuação correta
    json_utf8 = json.dumps(dados_backup, ensure_ascii=False, indent=4).encode('utf-8')
    
    return Response(
        json_utf8,
        mimetype='application/json',
        headers={'Content-Disposition': f'attachment;filename=backup_escola_{escola_id}.json'}
    )


# ------------------------------------
# 2. LISTAR E AGRUPAR (Via PostgreSQL)
# ------------------------------------
@app.route('/livros')
def listar_livros():
    if 'usuario_id' not in session: 
        return redirect(url_for('index'))

    # Busca todos os livros DESTA escola no Banco de Dados
    livros_banco = Livro.query.filter_by(escola_id=session['escola_id']).all()
    
    livros_agrupados = {}

    for livro in livros_banco:
        titulo = livro.titulo.strip()
        
        # Lógica de Agrupamento por Quantidade
        if titulo in livros_agrupados:
            livros_agrupados[titulo]['quantidade'] += 1
        else:
            livros_agrupados[titulo] = {
                'id': livro.id, 
                'titulo': titulo,
                'autor': livro.autor,
                'ano': livro.ano,
                'status': 'Disponível',
                'quantidade': 1
            }

    livros_da_escola = list(livros_agrupados.values())
    return render_template('livros.html', livros=livros_da_escola)

# ------------------------------------
# 3. EXCLUIR LIVRO (Via PostgreSQL)
# ------------------------------------
@app.route('/livros/deletar/<int:id>')
def deletar_livro(id):
    if 'usuario_id' not in session: 
        return redirect(url_for('index'))
        
    # Puxa o livro específico do banco
    livro = Livro.query.get(id)
    
    # Segurança: Verifica se o livro existe e se pertence à escola do usuário logado
    if livro and str(livro.escola_id) == str(session['escola_id']):
        db.session.delete(livro)
        db.session.commit()
        flash('Uma unidade do livro foi removida do acervo.', 'success')
    else:
        flash('Livro não encontrado ou você não tem permissão.', 'danger')

    return redirect(url_for('listar_livros'))

# ------------------------------------
# 1. ADICIONAR LIVRO (Via PostgreSQL)
# ------------------------------------
@app.route('/livros/adicionar', methods=['POST'])
def adicionar_livro():
    if 'usuario_id' not in session: return redirect(url_for('index'))
    
    titulo = request.form.get('titulo')
    autor = request.form.get('autor')
    ano = request.form.get('ano')
    isbn = request.form.get('isbn')
    classificacao = request.form.get('classificacao', 'Geral')
    
    # NOVIDADE: Pega a quantidade. Se o campo vier vazio ou não existir, cadastra 1.
    quantidade = int(request.form.get('quantidade', 1))
    
    if not titulo or not autor:
        flash('Título e Autor são obrigatórios!', 'danger')
        return redirect(url_for('listar_livros'))
        
    # O "Loop Mágico": Repete o cadastro pela quantidade de vezes informada
    for _ in range(quantidade):
        novo_livro = Livro(
            escola_id=session['escola_id'],
            titulo=titulo, 
            autor=autor, 
            ano=ano, 
            isbn=isbn,
            classificacao=classificacao, 
            id_usuario_cadastro=session['usuario_id']
        )
        db.session.add(novo_livro)
        
    db.session.commit() # Salva todos os exemplares de uma única vez na nuvem
    
    flash(f'{quantidade} unidade(s) do livro "{titulo}" adicionada(s) com sucesso!', 'success')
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


# ------------------------------------
# GERENCIAR ESTUDANTES / PROFESSORES
# ------------------------------------
@app.route('/estudantes', methods=['GET', 'POST'])
def estudantes():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))

    # Se o usuário clicou no botão "Cadastrar" (Enviou o formulário)
    if request.method == 'POST':
        # 1. PESCANDO OS DADOS DO FORMULÁRIO HTML
        nome = request.form.get('nome')
        serie = request.form.get('serie')
        telefone = request.form.get('telefone')
        matricula = request.form.get('matricula') # <-- Nova linha aqui!

        # Validação básica de segurança
        if not nome:
            flash('O campo Nome é obrigatório!', 'danger')
            return redirect(url_for('estudantes'))

        # 2. SALVANDO NO BANCO DE DADOS (PostgreSQL)
        novo_estudante = Estudante(
            escola_id=session['escola_id'],
            nome=nome,
            matricula=matricula, # <-- E nova linha aqui!
            serie=serie,
            telefone=telefone
        )
        db.session.add(novo_estudante)
        db.session.commit()
        
        flash('Cadastro realizado com sucesso!', 'success')
        return redirect(url_for('estudantes'))

    # Se for apenas para exibir a página (GET), carrega a lista da escola
    id_escola = session.get('escola_id', 1)
    lista_estudantes = Estudante.query.filter_by(escola_id=id_escola).all()
    return render_template('estudantes.html', estudantes=lista_estudantes)

@app.route('/equipamentos/<tipo>')
def listar_equipamentos(tipo):
    itens = Equipamento.query.filter_by(escola_id=session['escola_id']).all()
    # Puxamos todos os estudantes para o dropdown de empréstimo
    estudantes = Estudante.query.filter_by(escola_id=session['escola_id']).all()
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

# -------------------------------------------------------------
# EXPORTAÇÃO DE ESTUDANTES EM FORMATO JSON
# -------------------------------------------------------------
@app.route('/estudantes/exportar_json')
def exportar_estudantes_json():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))
        
    estudantes = Estudante.query.filter_by(escola_id=session['escola_id']).all()
    
    # Converte os estudantes do banco em uma lista de dicionários Python
    dados = [
        {
            "id": est.id,
            "matricula": est.matricula or "",
            "nome": est.nome,
            "serie": est.serie or "",
            "telefone": est.telefone or ""
        }
        for est in estudantes
    ]
    
    # Gera a resposta formatada para download de arquivo .json
    json_utf8 = json.dumps(dados, ensure_ascii=False, indent=4).encode('utf-8')
    
    return Response(
        json_utf8,
        mimetype='application/json',
        headers={'Content-Disposition': 'attachment;filename=estudantes.json'}
    )

# ------------------------------------
# DIRETOR: CRIAR NOVO USUÁRIO OPERADOR
# ------------------------------------
@app.route('/diretor/usuario/novo', methods=['POST'])
def novo_usuario():
    # Segurança: Garante que apenas um Diretor autenticado faz isto
    if 'usuario_id' not in session or session.get('usuario_cargo') != 'Diretor':
        flash('Acesso restrito.', 'danger')
        return redirect(url_for('dashboard'))
        
    nome = request.form.get('nome')
    login_user = request.form.get('login')
    senha = request.form.get('senha')
    cargo = request.form.get('cargo')
    
    
    # Validação Básica: Impede campos vazios
    if not nome or not login_user or not senha or not cargo:
        flash('Todos os campos são obrigatórios!', 'warning')
        return redirect(url_for('portal_diretor'))
    
    # Verifica se o login já existe no banco de dados
    usuario_existente = Usuario.query.filter_by(login=login_user).first()
    if usuario_existente:
        flash('Este login já está em uso por outro funcionário.', 'danger')
    else:
        # Cria o novo utilizador utilizando o modelo seguro
        novo = Usuario(nome=nome, login=login_user, cargo=cargo, escola_id=session['escola_id'])
        novo.set_senha(senha) # Transforma a senha em Hash criptografado!
        
        db.session.add(novo)
        db.session.commit()
        flash(f'Funcionário {nome} cadastrado com sucesso!', 'success')
        
    return redirect(url_for('portal_diretor'))

# ------------------------------------
# TELA DE AGENDAMENTO DE IMPRESSÃO
# ------------------------------------
@app.route('/impressoes/novo')
def nova_impressao_tela():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))
    
    # Coleta os estudantes para o campo de seleção do formulário
    estudantes = Estudante.query.order_by(Estudante.nome).all()
    return render_template('agendamento.html', estudantes=estudantes)

# ------------------------------------
# PROCESSAR CÁLCULO E SALVAR IMPRESSÃO
# ------------------------------------
@app.route('/impressoes/salvar', methods=['POST'])
def salvar_impressao():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))
        
    id_estudante = request.form.get('id_estudante')
    descricao = request.form.get('descricao')
    tipo_impressao = request.form.get('tipo_impressao')
    serie = request.form.get('serie')
    turno = request.form.get('turno')
    opcao_pagina = request.form.get('opcao_pagina')
    
    # Captura o valor do formulário de forma segura
    qtd_original = int(request.form.get('quantidade', 1))
    
    # Aplica a matemática do Backlog
    if opcao_pagina == 'Frente e Verso':
        import math
        qtd_final = math.ceil(qtd_original / 2)
    else:
        qtd_final = qtd_original

    # Cria o registro usando EXATAMENTE as colunas do seu models.py
    nova_imp = Impressao(
        escola_id=session['escola_id'],
        id_estudante=id_estudante,
        descricao=descricao,
        tipo_impressao=tipo_impressao,
        serie=serie,
        turno=turno,
        opcao_pagina=opcao_pagina,
        quantidade_original=qtd_original, # Mapeado para o banco
        quantidade_final=qtd_final,       # Mapeado para o banco
        id_usuario_operacao=session['usuario_id']
    )
    
    db.session.add(nova_imp)
    db.session.commit()
    
    flash('Agendamento de impressão registrado com sucesso!', 'success')
    return redirect(url_for('dashboard'))

# ------------------------------------
# 🚀 PAINEL DO SUPER ADMIN (DONO DO SaaS)
# ------------------------------------
@app.route('/superadmin')
def superadmin():
    # Segurança Máxima: Só você entra aqui
    if 'usuario_id' not in session or session.get('usuario_cargo') != 'SuperAdmin':
        flash('Acesso negado. Área restrita à administração do sistema.', 'danger')
        return redirect(url_for('dashboard'))
    
    # Lista todas as escolas clientes cadastradas
    escolas = Escola.query.order_by(Escola.id.desc()).all()
    return render_template('super_admin.html', escolas=escolas)

@app.route('/superadmin/escola/nova', methods=['POST'])
def nova_escola_cliente():
    if 'usuario_id' not in session or session.get('usuario_cargo') != 'SuperAdmin':
        return redirect(url_for('index'))
        
    # Dados da nova Escola
    nome_escola = request.form.get('nome_escola')
    cnpj = request.form.get('cnpj')
    
    # Dados do primeiro Diretor dessa escola
    nome_diretor = request.form.get('nome_diretor')
    login_diretor = request.form.get('login_diretor'). strip()
    senha_diretor = request.form.get('senha_diretor').strip()
    
    if not nome_escola or not login_diretor or not senha_diretor:
        flash('Preencha os dados essenciais da escola e do diretor!', 'warning')
        return redirect(url_for('superadmin'))
        
    # 1º Passo: Salva a nova escola no banco para gerar o ID dela
    nova_escola = Escola(nome=nome_escola, cnpj=cnpj)
    db.session.add(nova_escola)
    db.session.commit() # O banco gera o nova_escola.id
    
    # 2º Passo: Cria o usuário Diretor já amarrado ao ID dessa nova escola
    novo_diretor = Usuario(
        nome=nome_diretor, 
        login=login_diretor, 
        cargo='Diretor', 
        escola_id=nova_escola.id # 🔒 A mágica acontece aqui!
    )
    novo_diretor.set_senha(senha_diretor)
    db.session.add(novo_diretor)
    db.session.commit()
    
    flash(f'Cliente "{nome_escola}" registrado! Entregue o login "{login_diretor}" ao diretor.', 'success')
    return redirect(url_for('superadmin'))

# Mudar status da Escola (Bloquear/Desbloquear)
@app.route('/superadmin/escola/status/<int:id>', methods=['POST'])
def alternar_status_escola(id):
    if session.get('usuario_cargo') != 'SuperAdmin': return redirect(url_for('index'))
    
    escola = Escola.query.get_or_404(id)
    # Proteção para você não bloquear a sua própria escola matriz
    if escola.id == 1:
        flash('A escola Matriz do sistema não pode ser bloqueada.', 'warning')
    else:
        escola.status = 'Bloqueada' if escola.status == 'Ativa' else 'Ativa'
        db.session.commit()
        flash(f'Status da escola "{escola.nome}" alterado para {escola.status}!', 'success')
        
    return redirect(url_for('superadmin'))

# Editar Nome e CNPJ da Escola
@app.route('/superadmin/escola/editar/<int:id>', methods=['POST'])
def editar_escola(id):
    if session.get('usuario_cargo') != 'SuperAdmin': return redirect(url_for('index'))
    
    escola = Escola.query.get_or_404(id)
    escola.nome = request.form.get('nome_escola')
    escola.cnpj = request.form.get('cnpj')
    db.session.commit()
    
    flash(f'Dados da escola "{escola.nome}" atualizados com sucesso!', 'success')
    return redirect(url_for('superadmin'))
def backup_escola(id):
    if session.get('usuario_cargo') != 'SuperAdmin': return redirect(url_for('index'))
    
    escola = Escola.query.get_or_404(id)
    
    # Busca todos os dados vinculados à escola
    livros = Livro.query.filter_by(escola_id=escola.id).all()
    estudantes = Estudante.query.filter_by(escola_id=escola.id).all()
    equipamentos = Equipamento.query.filter_by(escola_id=escola.id).all()
    
    # Empacota no formato JSON (Dicionário Python)
    dados_backup = {
        "escola": {
            "nome": escola.nome,
            "cnpj": escola.cnpj
        },
        "livros": [
            {"titulo": l.titulo, "autor": l.autor, "isbn": l.isbn, "ano": l.ano} for l in livros
        ],
        "estudantes": [
            {"nome": e.nome, "serie": e.serie, "telefone": e.telefone} for e in estudantes
        ],
        "equipamentos": [
            {"nome": eq.nome, "tipo": eq.tipo} for eq in equipamentos
        ]
    }
    
    # Converte para texto JSON formatado (bonito e legível)
    json_str = json.dumps(dados_backup, ensure_ascii=False, indent=4)
    
    # Força o navegador a baixar o arquivo em vez de tentar abrir na tela
    return Response(
        json_str, 
        mimetype='application/json', 
        headers={'Content-Disposition': f'attachment;filename=backup_{escola.nome.replace(" ", "_")}.json'}
    )



# -----------------------------------------------------
# Excluir Escola (Hard Delete)
# -----------------------------------------------------
@app.route('/superadmin/escola/excluir/<int:id>', methods=['POST'])
def excluir_escola(id):
    if session.get('usuario_cargo') != 'SuperAdmin': return redirect(url_for('index'))
    
    escola = Escola.query.get_or_404(id)
    
    # Proteção 1: Nunca excluir a escola Matriz do sistema
    if escola.id == 1:
        flash('Segurança: A escola Matriz do sistema não pode ser excluída.', 'danger')
        return redirect(url_for('superadmin'))
        
    try:
        # Apaga os usuários (diretores/operadores) vinculados a esta escola primeiro
        Usuario.query.filter_by(escola_id=escola.id).delete()
        
        # Apaga a escola
        db.session.delete(escola)
        db.session.commit()
        flash(f'A escola "{escola.nome}" foi excluída definitivamente do sistema.', 'success')
        
    except Exception as e:
        # Proteção 2: Se a escola já tiver livros ou alunos, o banco impede a exclusão.
        db.session.rollback()
        flash('Erro de Integridade: Não é possível excluir esta escola pois ela já possui registros (livros/alunos/empréstimos) atrelados a ela. Recomendamos apenas Bloquear o acesso.', 'warning')
        
    return redirect(url_for('superadmin'))

# ------------------------------------
# CONCLUIR IMPRESSÃO
# ------------------------------------
@app.route('/impressoes/concluir/<int:id>')
def concluir_impressao(id):
    if 'usuario_id' not in session: 
        return redirect(url_for('index'))
        
    impressao = Impressao.query.get(id)
    
    # Verifica se a impressão existe e se é da mesma escola
    if impressao and str(impressao.escola_id) == str(session['escola_id']):
        impressao.status = 'Concluída' # Muda o status
        db.session.commit()
        flash('Impressão marcada como concluída!', 'success')
        
    return redirect(url_for('dashboard')) # Volta para o painel

@app.route('/atualizar_banco')
def atualizar_banco():
    try:
        # Tenta adicionar as colunas no banco de dados existente
        db.session.execute(db.text('ALTER TABLE impressao ADD COLUMN folhas INTEGER;'))
        db.session.execute(db.text("ALTER TABLE impressao ADD COLUMN status VARCHAR(20) DEFAULT 'Pendente';"))
        db.session.commit()
        return "Banco de dados atualizado com sucesso! Pode voltar ao sistema."
    except Exception as e:
        return f"Aviso (O banco já estava atualizado ou ocorreu um erro): {e}"

# -------------------------------------------------------------
# IMPORTAÇÃO EM LOTE VIA PDF (TABELAS E TEXTO)
# -------------------------------------------------------------
@app.route('/estudantes/importar_pdf', methods=['POST'])
def importar_pdf_estudantes():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))

    arquivo = request.files.get('arquivo_pdf')
    
    if not arquivo or arquivo.filename == '':
        flash('Nenhum arquivo PDF foi selecionado.', 'warning')
        return redirect(url_for('estudantes'))

    if not arquivo.filename.lower().endswith('.pdf'):
        flash('O arquivo precisa ser um PDF.', 'danger')
        return redirect(url_for('estudantes'))

    try:
        alunos_adicionados = 0
        
        with pdfplumber.open(io.BytesIO(arquivo.read())) as pdf:
            for pagina in pdf.pages:
                # =============================================================
                # MOTOR 1: LEITURA INTELIGENTE DE TABELAS (.extract_tables)
                # Resolve perfeitamente o PDF "Nome Matrícula Série Telefone"
                # =============================================================
                tabelas = pagina.extract_tables()
                for tabela in tabelas:
                    for linha in tabela:
                        # Ignora o cabeçalho da tabela ou linhas vazias
                        if not linha or any('Matrícula' in str(c) or 'Nome' in str(c) for c in linha if c):
                            continue
                        
                        # Limpa células nulas
                        colunas = [str(c).strip() if c else "" for c in linha]
                        
                        # CASO A: Tabela com 3 colunas -> ['Ana Silva', '48271935 2º Ano', '(21) 98765-4321']
                        if len(colunas) == 3:
                            nome_extraido = colunas[0]
                            mat_serie = colunas[1]
                            telefone_extraido = colunas[2]
                            
                            # Separa os números da matrícula do texto da série ("48271935 2º Ano")
                            match_ms = re.match(r'(\d+)\s*(.*)', mat_serie)
                            if match_ms:
                                matricula_extraida = match_ms.group(1).strip()
                                serie_extraida = match_ms.group(2).strip()
                            else:
                                matricula_extraida = ""
                                serie_extraida = mat_serie
                                
                            if nome_extraido:
                                novo_estudante = Estudante(
                                    escola_id=session['escola_id'],
                                    nome=nome_extraido,
                                    matricula=matricula_extraida,
                                    serie=serie_extraida,
                                    telefone=telefone_extraido
                                )
                                db.session.add(novo_estudante)
                                alunos_adicionados += 1

                        # CASO B: Tabela com 4 colunas -> ['Ana Silva', '48271935', '2º Ano', '(21) 98765-4321']
                        elif len(colunas) == 4:
                            if colunas[0].isdigit():
                                # Ordem: Matrícula | Nome | Série | Telefone
                                matricula_extraida, nome_extraido, serie_extraida, telefone_extraido = colunas
                            else:
                                # Ordem: Nome | Matrícula | Série | Telefone
                                nome_extraido, matricula_extraida, serie_extraida, telefone_extraido = colunas
                                
                            if nome_extraido:
                                novo_estudante = Estudante(
                                    escola_id=session['escola_id'],
                                    nome=nome_extraido,
                                    matricula=matricula_extraida,
                                    serie=serie_extraida,
                                    telefone=telefone_extraido
                                )
                                db.session.add(novo_estudante)
                                alunos_adicionados += 1

                # =============================================================
                # MOTOR 2: LEITURA POR REGEX DE TEXTO (Plano B para o SIGEduc)
                # Só executa se o arquivo não tiver tabelas desenhadas
                # =============================================================
                if alunos_adicionados == 0:
                    # layout=True força o Python a manter a ordem visual da esquerda para a direita
                    texto = pagina.extract_text(layout=True)
                    if not texto:
                        continue
                    
                    for linha in texto.split('\n'):
                        padrao_completo = r'(\d+)\s*[-–—]\s*([A-Za-zÀ-ÖØ-öø-ÿ\s]+?)\s*[-–—]\s*(.+?)\s*[-–—]\s*([0-9\s\-\(\)]+)'
                        padrao_sigeduc = r'(\d{8,25})[\s\|]+([A-Za-zÀ-ÖØ-öø-ÿ\s]+)'
                        padrao_invertido = r'([A-Za-zÀ-ÖØ-öø-ÿ\s]+?)\s{2,}(\d{6,20})\s+(.+?)\s{2,}([0-9\s\-\(\)]{8,})'
                        
                        match_completo = re.search(padrao_completo, linha)
                        match_sigeduc = re.search(padrao_sigeduc, linha)
                        match_invertido = re.search(padrao_invertido, linha)
                        
                        if match_completo:
                            matricula_extraida = match_completo.group(1).strip()
                            nome_extraido = match_completo.group(2).strip()
                            serie_extraida = match_completo.group(3).strip()
                            telefone_extraido = match_completo.group(4).strip()
                        elif match_invertido:
                            nome_extraido = match_invertido.group(1).strip()
                            matricula_extraida = match_invertido.group(2).strip()
                            serie_extraida = match_invertido.group(3).strip()
                            telefone_extraido = match_invertido.group(4).strip()
                        elif match_sigeduc:
                            matricula_extraida = match_sigeduc.group(1).strip()
                            nome_bruto = match_sigeduc.group(2)
                            nome_extraido = nome_bruto.replace('MATRICULADO', '').replace('|', '').strip()
                            serie_extraida = ""
                            telefone_extraido = ""
                        else:
                            continue
                            
                        novo_estudante = Estudante(
                            escola_id=session['escola_id'],
                            nome=nome_extraido,
                            matricula=matricula_extraida,
                            serie=serie_extraida,
                            telefone=telefone_extraido
                        )
                        db.session.add(novo_estudante)
                        alunos_adicionados += 1

        if alunos_adicionados > 0:
            db.session.commit()
            flash(f'Sucesso! {alunos_adicionados} alunos foram importados do PDF.', 'success')
        else:
            flash('Nenhum aluno encontrado. Verifique se o PDF está em um formato de tabela ou lista reconhecido.', 'warning')

    except Exception as e:
        db.session.rollback()
        flash(f'Erro ao processar o arquivo PDF: {str(e)}', 'danger')

    return redirect(url_for('estudantes'))

@app.route('/atualizar_banco_estudante')
def atualizar_banco_estudante():
    try:
        db.session.execute(db.text('ALTER TABLE estudante ADD COLUMN matricula VARCHAR(50);'))
        db.session.commit()
        return "Coluna matricula adicionada com sucesso! O banco está pronto."
    except Exception as e:
        return f"Aviso (O banco já estava atualizado ou ocorreu um erro): {e}"
    
# ------------------------------------
# EXCLUIR ESTUDANTE / PROFESSOR
# ------------------------------------
@app.route('/estudantes/deletar/<int:id>')
def deletar_estudante(id):
    if 'usuario_id' not in session: 
        return redirect(url_for('index'))
        
    estudante = Estudante.query.get(id)
    
    # Segurança: Verifica se o aluno existe e é da mesma escola do usuário logado
    if estudante and str(estudante.escola_id) == str(session['escola_id']):
        try:
            db.session.delete(estudante)
            db.session.commit()
            flash(f'Cadastro de {estudante.nome} removido com sucesso.', 'success')
        except Exception as e:
            # Se o aluno tiver algum empréstimo de livro ou impressão presa a ele, o banco impede a exclusão.
            db.session.rollback()
            flash('Não é possível excluir este aluno pois ele possui histórico de empréstimos ou impressões no sistema.', 'danger')
    else:
        flash('Aluno não encontrado ou você não tem permissão.', 'danger')

    return redirect(url_for('estudantes'))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)