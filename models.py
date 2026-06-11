from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

class Usuario(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    login = db.Column(db.String(50), unique=True, nullable=False)
    senha_hash = db.Column(db.String(255), nullable=False)
    cargo = db.Column(db.String(30), default='Operador') # 'Diretor' ou 'Operador'

    def set_senha(self, senha):
        self.senha_hash = generate_password_hash(senha)

    def verificar_senha(self, senha):
        return check_password_hash(self.senha_hash, senha)

class Livro(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    titulo = db.Column(db.String(200), nullable=False)
    autor = db.Column(db.String(200), nullable=False)
    ano = db.Column(db.Integer)
    isbn = db.Column(db.String(50))           # NOVO
    classificacao = db.Column(db.String(100))  # NOVO
    status = db.Column(db.String(20), default='Disponível')
    id_usuario_cadastro = db.Column(db.Integer, db.ForeignKey('usuario.id')) # Auditoria

class Estudante(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(200), nullable=False)
    serie = db.Column(db.String(50))
    telefone = db.Column(db.String(20))

class Emprestimo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    id_livro = db.Column(db.Integer, db.ForeignKey('livro.id')) # <- CORRIGIDO AQUI (era libro.id)
    id_estudante = db.Column(db.Integer, db.ForeignKey('estudante.id'))
    data_emprestimo = db.Column(db.DateTime, default=datetime.now)
    data_devolucao = db.Column(db.DateTime, nullable=True)
    id_usuario_operacao = db.Column(db.Integer, db.ForeignKey('usuario.id')) # Auditoria

    livro = db.relationship('Livro', backref='emprestimos')
    estudante = db.relationship('Estudante', backref='emprestimos_livro')

class Equipamento(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    tipo = db.Column(db.String(50), nullable=False)
    patrimonio = db.Column(db.String(50), unique=True)
    status = db.Column(db.String(20), default='Disponível')

class EmprestimoEquipamento(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    id_equipamento = db.Column(db.Integer, db.ForeignKey('equipamento.id'))
    id_estudante = db.Column(db.Integer, db.ForeignKey('estudante.id'))
    data_emprestimo = db.Column(db.DateTime, default=datetime.now)
    data_devolucao = db.Column(db.DateTime, nullable=True)
    id_usuario_operacao = db.Column(db.Integer, db.ForeignKey('usuario.id')) # Auditoria

    equipamento = db.relationship('Equipamento', backref='emprestimos_equip')
    estudante = db.relationship('Estudante', backref='emprestimos_equip_rel')

class Impressao(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    id_estudante = db.Column(db.Integer, db.ForeignKey('estudante.id'))
    descricao = db.Column(db.String(200), nullable=False)
    tipo_impressao = db.Column(db.String(50)) # Atividade/Prova - NOVO
    serie = db.Column(db.String(50))          # NOVO
    turno = db.Column(db.String(30))          # NOVO
    opcao_pagina = db.Column(db.String(30))   # Normal / Frente e Verso - NOVO
    quantidade_original = db.Column(db.Integer, default=1)
    quantidade_final = db.Column(db.Integer, default=1) # Calculado /2 se frente/verso
    status = db.Column(db.String(20), default='Pendente')
    data_solicitacao = db.Column(db.DateTime, default=datetime.now)
    id_usuario_operacao = db.Column(db.Integer, db.ForeignKey('usuario.id')) # Auditoria

    estudante = db.relationship('Estudante', backref='pedidos_impressao')