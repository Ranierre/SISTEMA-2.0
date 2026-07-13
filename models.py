from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

# ------------------------------------
# NOVA TABELA: ESCOLA
# ------------------------------------
class Escola(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(150), nullable=False)
    cnpj = db.Column(db.String(20))
    status = db.Column(db.String(20), default='Ativa') # 🔒 NOVO CAMPO: 'Ativa' ou 'Bloqueada'
    # Relacionamentos para facilitar buscas futuras
    usuarios = db.relationship('Usuario', backref='escola', lazy=True)
    livros = db.relationship('Livro', backref='escola_rel', lazy=True)

class Usuario(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    escola_id = db.Column(db.Integer, db.ForeignKey('escola.id'), nullable=False) # 🔒 O VÍNCULO MULTI-TENANT
    nome = db.Column(db.String(100), nullable=False)
    login = db.Column(db.String(50), unique=True, nullable=False)
    senha_hash = db.Column(db.String(255), nullable=False)
    cargo = db.Column(db.String(30), default='Operador')

    def set_senha(self, senha):
        self.senha_hash = generate_password_hash(senha)

    def verificar_senha(self, senha):
        return check_password_hash(self.senha_hash, senha)

class Livro(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    escola_id = db.Column(db.Integer, db.ForeignKey('escola.id'), nullable=False) # 🔒
    titulo = db.Column(db.String(200), nullable=False)
    autor = db.Column(db.String(200), nullable=False)
    ano = db.Column(db.Integer)
    isbn = db.Column(db.String(50))
    classificacao = db.Column(db.String(100))
    status = db.Column(db.String(20), default='Disponível')
    id_usuario_cadastro = db.Column(db.Integer, db.ForeignKey('usuario.id'))

class Estudante(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    escola_id = db.Column(db.Integer, db.ForeignKey('escola.id'), nullable=False) # 🔒
    nome = db.Column(db.String(200), nullable=False)
    serie = db.Column(db.String(50))
    telefone = db.Column(db.String(20))

class Emprestimo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    id_livro = db.Column(db.Integer, db.ForeignKey('livro.id'))
    id_estudante = db.Column(db.Integer, db.ForeignKey('estudante.id'))
    data_emprestimo = db.Column(db.DateTime, default=datetime.now)
    data_devolucao = db.Column(db.DateTime, nullable=True)
    id_usuario_operacao = db.Column(db.Integer, db.ForeignKey('usuario.id'))

    livro = db.relationship('Livro', backref='emprestimos')
    estudante = db.relationship('Estudante', backref='emprestimos_livro')

class Equipamento(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    escola_id = db.Column(db.Integer, db.ForeignKey('escola.id'), nullable=False) # 🔒
    nome = db.Column(db.String(100), nullable=False)
    tipo = db.Column(db.String(50), nullable=False)
    patrimonio = db.Column(db.String(50)) # Removido unique global para evitar conflitos entre escolas
    status = db.Column(db.String(20), default='Disponível')

class EmprestimoEquipamento(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    id_equipamento = db.Column(db.Integer, db.ForeignKey('equipamento.id'))
    id_estudante = db.Column(db.Integer, db.ForeignKey('estudante.id'))
    data_emprestimo = db.Column(db.DateTime, default=datetime.now)
    data_devolucao = db.Column(db.DateTime, nullable=True)
    id_usuario_operacao = db.Column(db.Integer, db.ForeignKey('usuario.id'))

    equipamento = db.relationship('Equipamento', backref='emprestimos_equip')
    estudante = db.relationship('Estudante', backref='emprestimos_equip_rel')

class Impressao(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    escola_id = db.Column(db.Integer, db.ForeignKey('escola.id'), nullable=False) # 🔒
    id_estudante = db.Column(db.Integer, db.ForeignKey('estudante.id'))
    descricao = db.Column(db.String(200), nullable=False)
    tipo_impressao = db.Column(db.String(50))
    serie = db.Column(db.String(50))
    turno = db.Column(db.String(30))
    opcao_pagina = db.Column(db.String(30))
    quantidade_original = db.Column(db.Integer, default=1)
    quantidade_final = db.Column(db.Integer, default=1)
    status = db.Column(db.String(20), default='Pendente')
    data_solicitacao = db.Column(db.DateTime, default=datetime.now)
    id_usuario_operacao = db.Column(db.Integer, db.ForeignKey('usuario.id'))
    folhas = db.Column(db.Integer, nullable=True, default=1) 
    status = db.Column(db.String(20), default='Pendente')

    estudante = db.relationship('Estudante', backref='pedidos_impressao')