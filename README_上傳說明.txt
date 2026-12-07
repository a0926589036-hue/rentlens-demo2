RentLens 新版公開部署
1. 請將 app.py、index.html、render.yaml 取代 GitHub 同名檔案。
2. data/listings.json 是虛構示範資料，若已有真實授權資料，不要覆蓋你的資料。
3. Render Source Code 選原本的 GitHub rentlens-demo。
4. Render Environment Variables 設 PUBLIC_DEMO=1。
5. Build Command = echo ready；Start Command = python app.py。
6. 部署後使用 Render 公開網址測試搜尋與智慧找房。
7. 本公開版禁用 /api/import 匯入；沒有真正的 OpenAI/Gemini 模型 API，也沒有自動 FB/591 爬蟲。
8. Render 免費服務無持久化磁碟，執行期間寫入的資料不保證保存。
