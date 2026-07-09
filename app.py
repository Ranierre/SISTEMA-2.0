import os
import json
import csv
from flask import Flask, render_template, request, redirect, url_for, flash, session, Response
from models import db, Escola, Usuario, Livro, Estudante, Emprestimo, Equipamento, EmprestimoEquipamento, Impressao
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
    impressoes = Impressao.query.filter_by(escola_id=id_escola, status='Pendente').all()
    ultimos_emprestimos = Emprestimo.query.join(Livro).filter(Livro.escola_id == id_escola).order_by(Emprestimo.id.desc()).limit(3).all()
    
    return render_template('dashboard.html', livros=ultimos_livros, impressoes=impressoes, emprestimos=ultimos_emprestimos)

import csv
import os

# ------------------------------------
# 📊 PORTAL EXCLUSIVO DO DIRETOR
# ------------------------------------
@app.route('/portal_diretor')
def portal_diretor():
    if 'usuario_id' not in session or session.get('usuario_cargo') != 'Diretor':
        flash('Acesso restrito à diretoria.', 'danger')
        return redirect(url_for('dashboard'))

    escola_id_atual = str(session.get('escola_id'))
    
    # 1. Puxa os usuários da escola do diretor
    usuarios = Usuario.query.filter_by(escola_id=session['escola_id']).all()

    # 2. Faz a contagem real de livros cadastrados por cada funcionário lendo o CSV
    contagem_livros_por_usuario = {}
    total_livros_escola = 0
    arquivo_csv = 'livros.csv'
    
    if os.path.isfile(arquivo_csv):
        with open(arquivo_csv, mode='r', encoding='utf-8') as f:
            reader = csv.reader(f)
            next(reader, None) # Pula o cabeçalho
            for linha in reader:
                # Verifica se a linha pertence a esta escola
                if linha and len(linha) >= 7 and str(linha[0]) == escola_id_atual:
                    total_livros_escola += 1
                    # A coluna índice 6 guarda o ID do usuário que fez o cadastro
                    id_operador = str(linha[6])
                    contagem_livros_por_usuario[id_operador] = contagem_livros_por_usuario.get(id_operador, 0) + 1

    # 3. Monta o relatório cruzando o funcionário com a produtividade dele
    relatorio_atividades = []
    for u in usuarios:
        qtd_livros = contagem_livros_por_usuario.get(str(u.id), 0)
        relatorio_atividades.append({
            'usuario': u,
            'livros': qtd_livros,
            'emprestimos': 0, # (Será atualizado quando migrarmos os empréstimos)
            'impressoes': 0   # (Será atualizado quando migrarmos as impressões)
        })

    # 4. Coleta os totais de alunos e impressões
    total_estudantes = Estudante.query.count()
    total_impressoes = Impressao.query.count()

    # 5. Envia TUDO de uma vez só para o HTML correto
    # IMPORTANTE: Verifique se o nome do seu arquivo HTML é 'portal_diretor.html' ou 'diretor.html'
    # e ajuste na linha abaixo se necessário.
    return render_template('portal_diretor.html', 
                           atividades=relatorio_atividades, 
                           usuarios=usuarios,
                           total_livros=total_livros_escola,
                           total_estudantes=total_estudantes,
                           total_impressoes=total_impressoes)
    
@app.route('/')
def index():
    return render_template('index.html')


# -----------------------------------------------------
# Rota 1: Listar e Agrupar Livros
# -----------------------------------------------------
@app.route('/livros')
def listar_livros():
    if 'usuario_id' not in session:
        return redirect(url_for('index'))

    escola_id_atual = str(session.get('escola_id'))
    arquivo_csv = 'livros.csv'
    
    # Dicionário inteligente para agrupar os livros pelo título
    livros_agrupados = {}

    if os.path.isfile(arquivo_csv):
        with open(arquivo_csv, mode='r', encoding='utf-8') as f:
            reader = csv.reader(f)
            cabecalho = next(reader, None) 
            
            for index, linha in enumerate(reader, start=1):
                # Verifica se a linha não está vazia e pertence à escola logada
                if linha and len(linha) >= 4 and str(linha[0]) == escola_id_atual:
                    titulo = linha[1].strip()
                    
                    # Se o livro já existe na lista, apenas soma +1 na quantidade
                    if titulo in livros_agrupados:
                        livros_agrupados[titulo]['quantidade'] += 1
                    # Se é um livro novo, cadastra ele com quantidade 1
                    else:
                        livros_agrupados[titulo] = {
                            'id': index, # Guarda o ID (linha) do primeiro exemplar para poder excluir
                            'titulo': titulo,
                            'autor': linha[2],
                            'ano': linha[3],
                            'status': 'Disponível',
                            'quantidade': 1
                        }

    # Transforma o dicionário de volta em uma lista para enviar ao HTML
    livros_da_escola = list(livros_agrupados.values())

    return render_template('livros.html', livros=livros_da_escola)

# -----------------------------------------------------
# Rota 2: Excluir Livro (Lendo do CSV)
# -----------------------------------------------------
@app.route('/livros/deletar/<int:id>')
def deletar_livro(id):
    if 'usuario_id' not in session: return redirect(url_for('index'))
    escola_id_atual = str(session.get('escola_id'))
    arquivo_csv = 'livros.csv'
    
    linhas_mantidas = []
    apagou_um = False

    if os.path.isfile(arquivo_csv):
        with open(arquivo_csv, mode='r', encoding='utf-8') as f:
            reader = csv.reader(f)
            cabecalho = next(reader, None)
            if cabecalho: linhas_mantidas.append(cabecalho)
            
            # Copia todas as linhas, MENOS a linha que o usuário mandou excluir
            for index, linha in enumerate(reader, start=1):
                if index == id and str(linha[0]) == escola_id_atual and not apagou_um:
                    apagou_um = True # Achou a linha exata, pula ela (deleta)
                    continue
                linhas_mantidas.append(linha)
        
        # Sobrescreve o arquivo com a linha removida
        if apagou_um:
            with open(arquivo_csv, mode='w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerows(linhas_mantidas)
            flash('Uma cópia do livro foi removida do acervo.', 'success')
        else:
            flash('Livro não encontrado.', 'danger')

    return redirect(url_for('listar_livros'))

@app.route('/livros/adicionar', methods=['POST'])
def adicionar_livro():
    # 1. O FIX: Pescando os dados que vieram do formulário HTML
    titulo = request.form.get('titulo')
    autor = request.form.get('autor')
    ano = request.form.get('ano')
    isbn = request.form.get('isbn')
    classificacao = request.form.get('classificacao', 'Geral') 

    # 2. Gravando no nosso banco de dados em tabela CSV
    arquivo_csv = 'livros.csv'
    arquivo_existe = os.path.isfile(arquivo_csv)
    
    with open(arquivo_csv, mode='a', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        
        # Se for o primeiro registro do sistema, cria os cabeçalhos das colunas
        if not arquivo_existe:
            writer.writerow([
                'escola_id', 'titulo', 'autor', 'ano', 'isbn', 'classificacao', 'id_usuario_cadastro'
            ])
            
        # Salva a linha com os dados devidamente capturados e o carimbo da escola
        writer.writerow([
            session.get('escola_id'),
            titulo,
            autor,
            ano,
            isbn,
            classificacao,
            session.get('usuario_id')
        ])

    flash('Livro adicionado com sucesso ao acervo!', 'success')
    return redirect(url_for('listar_livros'))

@app.route('/livros/editar/<int:id>', methods=['POST'])
def editar_livro(id):
    livro = Livro.query.get(id)
    livro.titulo = request.form['titulo']
    livro.autor = request.form['autor']
    livro.ano = request.form['ano']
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
            escola_id=session['escola_id'],
            nome=nome,
            serie=serie,
            telefone=telefone
        )
        db.session.add(novo)
        db.session.commit()
    estudantes = Estudante.query.filter_by(escola_id=session['escola_id']).all()
    return render_template('estudantes.html', estudantes=estudantes)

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

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)