from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class Livro(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    titulo = db.Column(db.String(200), nullable=False)
    autor = db.Column(db.String(200), nullable=False)
    ano = db.Column(db.Integer)
    status = db.Column(db.String(20), default='Disponível')

class Estudante(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(200), nullable=False)
    serie = db.Column(db.String(50)) 
    telefone = db.Column(db.String(20)) 

class Emprestimo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    id_livro = db.Column(db.Integer, db.ForeignKey('livro.id'))
    id_estudante = db.Column(db.Integer, db.ForeignKey('estudante.id'))
    data_emprestimo = db.Column(db.DateTime, default=db.func.current_timestamp())
    data_devolucao = db.Column(db.DateTime, nullable=True)
    
    # Relacionamentos para facilitar a busca por nome
    livro = db.relationship('Livro', backref='emprestimos')
    estudante = db.relationship('Estudante', backref='emprestimos')
    
class Equipamento(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False) # Ex: "Epson X41", "Chromebook 01"
    tipo = db.Column(db.String(50), nullable=False) # Ex: "DataShow" ou "Chromebook"
    patrimonio = db.Column(db.String(50), unique=True)
    status = db.Column(db.String(20), default='Disponível')

class EmprestimoEquipamento(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    id_equipamento = db.Column(db.Integer, db.ForeignKey('equipamento.id'))
    id_estudante = db.Column(db.Integer, db.ForeignKey('estudante.id')) # Reutilizando a tabela Estudante
    data_emprestimo = db.Column(db.DateTime, default=db.func.current_timestamp())
    data_devolucao = db.Column(db.DateTime, nullable=True)

    # Relacionamentos
    equipamento = db.relationship('Equipamento', backref='emprestimos')
    estudante = db.relationship('Estudante', backref='emprestimos_equip')
    
class Impressao(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    id_estudante = db.Column(db.Integer, db.ForeignKey('estudante.id'))
    descricao = db.Column(db.String(200), nullable=False) # O que será impresso
    quantidade = db.Column(db.Integer, default=1)
    status = db.Column(db.String(20), default='Pendente') # Pendente ou Concluída
    data_solicitacao = db.Column(db.DateTime, default=datetime.utcnow)
    
    estudante = db.relationship('Estudante', backref='pedidos_impressao')