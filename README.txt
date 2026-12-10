BE⭐︎斬 v5.1
Render Web Service: build pip install -r requirements.txt
start gunicorn --workers 1 --threads 8 --bind 0.0.0.0:$PORT server:app
環境変数 DATABASE_URL (Supabase Session pooler URI), ADMIN_PASSWORD (新規), EVENT_TOKEN (24文字以上のランダムな英数字), PUBLIC_URL (HTTPS公開URL、推奨)。URIのパスワードは必要に応じURLエンコード。
/admin で設定保存後、結果更新を押して参加URLをコピーし、グループLINEに共有。参加者は名前だけ入力。同じ名前は同じ席。URL転送や別名での抽選は運用で防止。リセット後もURLは同じ。URL変更にはEVENT_TOKEN変更が必要。
本番前に同時抽選、再抽選、再起動後の保存、スマホ表示を確認。
