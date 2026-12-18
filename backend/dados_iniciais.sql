-- Meu Dinheiro — dados de exemplo gravados só quando o banco é criado pela primeira vez.

INSERT INTO categorias (chave, nome, cor, tipo, limite_mensal) VALUES
  ('salario',     'Salário',     '#7FBFA0', 'income',  0),
  ('freelance',   'Freelance',   '#A7D9BE', 'income',  0),
  ('outros_r',    'Outros',      '#CFCABA', 'income',  0),
  ('moradia',     'Moradia',     '#D4AF6A', 'expense', 2200),
  ('alimentacao', 'Alimentação', '#E0847F', 'expense', 900),
  ('compras',     'Compras',     '#B79AE0', 'expense', 400),
  ('transporte',  'Transporte',  '#7FBFA0', 'expense', 350),
  ('educacao',    'Educação',    '#6FC2C6', 'expense', 300),
  ('lazer',       'Lazer',       '#8CA9D8', 'expense', 250),
  ('saude',       'Saúde',       '#D98CB3', 'expense', 300),
  ('outros',      'Outros',      '#9AA5A3', 'expense', 200);

INSERT INTO contas (id, nome, saldo) VALUES
  (1, 'Nubank', 6480.5),
  (2, 'Itaú', 3200.0),
  (3, 'Dinheiro em espécie', 350.0);

INSERT INTO cartoes (id, nome, limite_total, limite_usado, fechamento, vencimento) VALUES
  (1, 'Nubank Ultravioleta', 5000, 3250.8, 12, 20),
  (2, 'Itaú Click', 2500, 640.0, 5, 15);

INSERT INTO transacoes (id, titulo, data, categoria, tipo, valor, conta_id, cartao_id) VALUES
  (1,  'Salário',                '2026-09-05', 'salario',     'income',  6800.0, 1, NULL),
  (2,  'Projeto freelance',      '2026-09-08', 'freelance',   'income',  1400.0, 1, NULL),
  (3,  'Supermercado',           '2026-09-03', 'alimentacao', 'expense', 540.3,  NULL, 1),
  (4,  'Uber / 99',              '2026-09-04', 'transporte',  'expense', 86.5,   NULL, 1),
  (5,  'Cinema com amigos',      '2026-09-06', 'lazer',       'expense', 120.0,  NULL, 1),
  (6,  'Aluguel',                '2026-09-05', 'moradia',     'expense', 1800.0, 1, NULL),
  (7,  'Farmácia',               '2026-09-09', 'saude',       'expense', 95.4,   2, NULL),
  (8,  'Curso online de inglês', '2026-09-10', 'educacao',    'expense', 249.9,  NULL, 2),
  (9,  'Loja de roupas',         '2026-09-12', 'compras',     'expense', 310.0,  NULL, 1),
  (10, 'Conta de luz',           '2026-09-07', 'moradia',     'expense', 210.75, 1, NULL),
  (11, 'Restaurante',            '2026-09-14', 'alimentacao', 'expense', 168.0,  NULL, 1),
  (12, 'Gasolina',               '2026-09-11', 'transporte',  'expense', 220.0,  2, NULL);

INSERT INTO metas (id, titulo, valor_alvo, valor_atual, categoria, data_limite, prioridade) VALUES
  (1, 'Viagem para a praia',     4000,  2350, 'lazer',    '2026-12-20', 'Alta'),
  (2, 'Reserva de emergência',   15000, 9200, 'outros',   '2027-03-01', 'Alta'),
  (3, 'Notebook novo',           6500,  3900, 'compras',  '2026-11-15', 'Média'),
  (4, 'Curso de especialização', 2500,  800,  'educacao', '2026-10-30', 'Baixa');

INSERT INTO aportes_meta (meta_id, data, valor) VALUES
  (1, '2026-08-10', 1000), (1, '2026-09-05', 1350),
  (2, '2026-07-01', 4000), (2, '2026-08-01', 2600), (2, '2026-09-01', 2600),
  (3, '2026-09-01', 3900),
  (4, '2026-09-10', 800);

INSERT INTO compras_planejadas (nome, categoria, valor_estimado, data_desejada, prioridade, comprado) VALUES
  ('Fone de ouvido bluetooth',      'compras',  350, '2026-09-30', 'Média', 0),
  ('Cadeira de escritório',         'compras',  890, '2026-10-15', 'Alta',  0),
  ('Presente de aniversário (mãe)', 'outros',   200, '2026-09-25', 'Alta',  0),
  ('Livro — Pai Rico, Pai Pobre',   'educacao', 45,  '2026-10-05', 'Baixa', 1),
  ('Air fryer',                     'compras',  420, '2026-11-20', 'Média', 0),
  ('Tênis de corrida',              'compras',  550, '2026-12-01', 'Baixa', 0);

INSERT INTO compras_rapidas (nome, quantidade, valor_real, marcado) VALUES
  ('Arroz', 2, 24.9, 1),
  ('Feijão', 1, 8.5, 1),
  ('Leite', 6, NULL, 0),
  ('Café', 1, NULL, 0),
  ('Frutas variadas', 1, 32.0, 1);
