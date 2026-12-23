-- Horário em que o Kubernetes deveria ter iniciado a execução. Nulo quando o disparo foi manual.
ALTER TABLE execucao ADD COLUMN IF NOT EXISTS agendado_para timestamptz;
