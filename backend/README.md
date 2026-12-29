# API de histórico AutoFipe

Backend FastAPI com SQLite em disco persistente.

## Executar localmente

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
set DB_PATH=./data/autofipe.db
uvicorn main:app --reload --port 8000
```

No Windows PowerShell, defina a variável com:
```powershell
$env:DB_PATH="./data/autofipe.db"
uvicorn main:app --reload --port 8000
```

Verifique `http://localhost:8000/health`.

## Publicar no Render

1. Entre no Render e escolha **New → Blueprint**.
2. Conecte este repositório e selecione o arquivo `render.yaml`.
3. Confirme a criação do serviço `autofipe-history` e do disco persistente.
4. O serviço ficará disponível em `https://autofipe-history.onrender.com`, conforme o nome configurado no Blueprint.
5. Se alterar o domínio, defina `window.AUTO_FIPE_API` antes dos scripts no `autofipe.html`.

O Blueprint usa plano Starter porque o SQLite precisa de disco persistente. O serviço não foi implantado automaticamente por este commit; a publicação e eventual cobrança precisam ser confirmadas na conta Render.

## Como os dados são guardados

- Cada consulta envia um snapshot para `POST /api/snapshots`.
- `GET /api/history/{code_fipe}?year_id=...` devolve os registros armazenados.
- Os veículos consultados entram na lista de acompanhamento.
- No primeiro dia de cada mês, o agendador consulta a referência FIPE mais recente para os veículos acompanhados e grava um novo ponto.
- A chave única por código FIPE, ano e referência evita duplicar o mesmo mês.

## Observações

A coleta mensal acompanha os veículos que já foram consultados no AutoFipe. O histórico anterior ao primeiro registro não pode ser reconstruído automaticamente se o provedor não o disponibilizar. A primeira série própria começa com as consultas atuais e cresce ao longo dos meses.
