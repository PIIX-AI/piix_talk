<div align="center">

# PIIX Talk

**Luyện viết tiếng Anh bằng cách nhắn tin với đồng nghiệp AI, chạy hoàn toàn trên máy bạn.**<br>
*Practise written English by chatting with AI coworkers, entirely on your own computer.*

[![Checks](https://github.com/PIIX-AI/piix_talk/actions/workflows/checks.yml/badge.svg)](https://github.com/PIIX-AI/piix_talk/actions/workflows/checks.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Python 3.14](https://img.shields.io/badge/python-3.14-3776AB?logo=python&logoColor=white)
![LM Studio](https://img.shields.io/badge/model-LM%20Studio-4B5563)
![100% local](https://img.shields.io/badge/data-100%25%20local-16A34A)

**[Tiếng Việt](#tiếng-việt)** · **[English](#english)** · [Liên hệ / Contact](#liên-hệ)

<a href="https://github.com/PIIX-AI/piix_talk/stargazers"><img src="https://img.shields.io/github/stars/PIIX-AI/piix_talk?style=for-the-badge&logo=github&label=Star&color=F5C518&logoColor=white" alt="Tặng PIIX Talk một star trên GitHub / Star PIIX Talk on GitHub"></a>
<a href="https://ko-fi.com/piixteam"><img src="https://ko-fi.com/img/githubbutton_sm.svg" alt="Ủng hộ PIIX trên Ko-fi / Support PIIX on Ko-fi"></a>

<a href="https://www.tiktok.com/@ongkechuyengiay"><img src="https://img.shields.io/badge/TikTok-@ongkechuyengiay-000000?style=for-the-badge&logo=tiktok&logoColor=white" alt="TikTok @ongkechuyengiay"></a>
<a href="https://www.youtube.com/@ongkechuyengiay"><img src="https://img.shields.io/badge/YouTube-@ongkechuyengiay-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="YouTube @ongkechuyengiay"></a>

<sub>Miễn phí và mã nguồn mở. Một ⭐ star, một ly cà phê hay một lượt theo dõi đều giúp nhóm làm tiếp.<br>
Free and open source. A ⭐ star, a coffee or a follow helps the team keep building it.</sub>

<img src="docs/screenshots/chat.png" alt="PIIX Talk: tin nhắn trực tiếp có một câu được sửa" width="860">

</div>

<a id="tiếng-việt"></a>

## Tiếng Việt

PIIX Talk giúp người Việt luyện viết tiếng Anh bằng cách nhắn tin với đồng nghiệp AI trong một app chat giống Slack.
Bạn gõ tiếng Anh, chưa biết từ nào thì chen tiếng Việt. App sửa từng câu bạn gửi, biến lỗi thành thẻ ôn và cho bạn
thấy mình tiến bộ ra sao.

- 💬 **Chat như ở chỗ làm**: sáu đồng nghiệp với vai trò và giọng điệu riêng, ba kênh nhóm, tin tự nhắn và tag `@tên`.
- ✍️ **Sửa từng câu**: lỗi chính, câu tự nhiên hơn và giải thích bằng tiếng Việt. Bạn tự gõ lại cho đúng.
- 🔁 **Ôn đúng lỗi của mình**: lỗi thành thẻ ôn ngắt quãng, kèm đoạn chat gốc và ý cần nói.
- 📈 **Thấy mình tiến bộ**: chuỗi ngày học, lỗi trên 100 từ, lỗi cũ có quay lại không.
- 🔒 **Riêng tư**: model chạy trong [LM Studio](https://lmstudio.ai), dữ liệu nằm trong một file SQLite trên máy bạn.

### Ủng hộ

⭐ **Thấy PIIX Talk hữu ích? Bấm [Star](https://github.com/PIIX-AI/piix_talk) ở góc trên bên phải trang repo.** Chỉ mất
một giây, và mỗi star giúp thêm nhiều người học tiếng Anh tìm thấy app.

PIIX Talk miễn phí và mã nguồn mở. Nếu app giúp bạn luyện tiếng Anh,
[một ly cà phê trên Ko-fi](https://ko-fi.com/piixteam) giúp nhóm có thêm thời gian sửa lỗi, đo model mới và thêm tính
năng. Ủng hộ là tự nguyện: app không khoá tính năng nào.

Không ủng hộ bằng tiền cũng được: một lượt theo dõi cũng giúp nhóm rất nhiều. Nhóm còn làm **Ông Kể Chuyện Giấy**, kênh
kể chuyện dân gian Việt Nam bằng hình cắt giấy thủ công, trên [TikTok](https://www.tiktok.com/@ongkechuyengiay) và
[YouTube](https://www.youtube.com/@ongkechuyengiay).

**Mục lục:** [Ảnh chụp](#ảnh-chụp-giao-diện) · [Bắt đầu](#bắt-đầu) · [Cấu hình](#cấu-hình) ·
[Tính năng](#tính-năng) · [Model](#model-và-độ-chính-xác) · [Bảo mật](#quyền-riêng-tư-và-bảo-mật) ·
[Đóng góp](#đóng-góp) · [Liên hệ](#liên-hệ)

### Ảnh chụp giao diện

| Kênh nhóm | Ôn tập |
| :---: | :---: |
| ![Kênh nhóm với nhiều đồng nghiệp](docs/screenshots/channel.png) | ![Một thẻ ôn tập](docs/screenshots/review.png) |
| **Tiến bộ** | **Dịch** |
| ![Trang tiến bộ](docs/screenshots/progress.png) | ![Tab dịch](docs/screenshots/translate.png) |

### Bắt đầu

Bạn cần [uv](https://docs.astral.sh/uv/) và [LM Studio](https://lmstudio.ai) 0.4 trở lên.

1. Trong LM Studio, mở **Developer** → **Start Server**.
2. Chạy app:

   ```bash
   git clone https://github.com/PIIX-AI/piix_talk.git
   cd piix_talk
   uv sync
   uv run piix-talk
   ```

3. Mở <http://127.0.0.1:8765>. Bấm nút model ở cuối sidebar để chọn model, hoặc tải model LM Studio chưa có.

App chỉ dùng ba model đã được đo độ chính xác:

| Model | Dung lượng | Hợp với máy |
| --- | :---: | --- |
| `google/gemma-4-e4b` (mặc định) | ~7 GB | Từ 16 GB RAM, nhanh nhất |
| `google/gemma-4-12b` bản 6bit | ~10 GB | 24 GB, sửa câu gần bằng 26B |
| `google/gemma-4-26b-a4b-qat` | ~16 GB | Từ 32 GB, chính xác nhất |

> [!TIP]
> Với `gemma-4-12b`, hãy chọn bản **6bit** trong **My Models** của LM Studio. Nếu LM Studio đang dùng bản khác, app
> sẽ nhắc bạn.

### Cấu hình

Đặt biến môi trường, hoặc copy `.env.example` thành `.env` rồi sửa:

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `LMSTUDIO_URL` | `http://127.0.0.1:1234/v1` | Địa chỉ LM Studio (cũng đổi được trong hộp thoại model) |
| `PORT` | `8765` | Cổng của app |
| `PIIX_TALK_DB` | `data/piix_talk.db` | File SQLite |
| `RELOAD` | | `1` để tự reload khi sửa code |

Database cũ (`data/pii_talk.db` hoặc biến `PII_TALK_DB`) vẫn được dùng tiếp.

### Tính năng

#### 💬 Người và kênh để nhắn

| Người | Vai trò | Giọng |
| --- | --- | --- |
| Sam | Bạn thân | Thân mật |
| Jordan | Đồng nghiệp cùng team | Thân mật |
| Morgan | Quản lý | Trang trọng |
| Alex | Tech lead | Thân mật |
| Priya | Khách hàng | Trang trọng |
| Taylor | Người phỏng vấn | Trang trọng |

- **Tin nhắn trực tiếp**: mỗi người một luồng tin. **Chủ đề mới** mở chủ đề tiếp theo, và người kia nhắn trước.
- **Kênh nhóm**: #team-dev, #proj-acme (có khách hàng) và #random. Các thành viên nói chuyện với nhau, thả reaction và
  thỉnh thoảng tag `@tên` bạn. Gõ `@` để tag lại họ, kể cả người ngoài kênh.
- **Đồng nghiệp tự nhắn**: họ nhắc lại chủ đề đang dở, nhắn riêng chủ đề mới, và các kênh tự có tin mới. Bấm **👍** ở
  tin cuối để kết thúc chủ đề. Tin nhắn riêng và tin tag bạn hiện thông báo ở góc màn hình.
- **Trang chính**: chuỗi ngày học, số thẻ cần ôn và ba gợi ý trò chuyện cho hôm nay.
- **Ủng hộ & liên hệ** (cuối sidebar, và cuối trang chính): ủng hộ qua Ko-fi, theo dõi kênh TikTok, YouTube của nhóm,
  và theo dõi PIIX trên website.
- **Tên, trạng thái và nhịp** (bấm vào tên trên sidebar): tên để được tag; **Bận** hoặc **Offline** để tạm dừng
  tin tự nhắn; nhịp **Nhanh / Vừa / Chậm**, kèm lượt nhắn tiếp theo là gì và lúc nào tới.
- **Ngôn ngữ giao diện**: nút **EN** / **VI** cạnh chữ PIIX Talk. Lời giải thích và bản dịch của model luôn là tiếng
  Việt.

#### ✍️ Sửa câu

- Dưới mỗi tin của bạn là lỗi chính (sai → đúng, giải thích tiếng Việt) và câu **Tự nhiên hơn**. Câu đúng chỉ có một
  dòng. Lỗi khác và phần **Việt → Anh** nằm trong **▾ Xem thêm**. Nút **↻** để chấm lại.
- **📐 Cấu trúc câu**: khung câu dùng lại được, ví dụ `Can we push [something] back to [time]?`, kèm ví dụ.
- **💡 Gợi ý**: ba cách trả lời (ngắn, chi tiết, hỏi lại) kèm nghĩa. Gợi ý đưa vào ô nhập để bạn sửa, không tự gửi.
- **Tiếng Việt** ở đầu hội thoại bật hoặc tắt bản dịch tin của AI. **💡 Giải thích** cho ý chính, thành ngữ và tiếng
  lóng của một tin. **🔊 Nghe** đọc to, **+ Ôn** lưu câu hoặc cụm để ôn.
- Tab **Dịch**: gõ tiếng Việt để xem cách nói tiếng Anh, kèm bản thân mật và bản trang trọng, hoặc dán tiếng Anh để
  xem nghĩa. Từ và cụm nên học có nút **+ Ôn**.

#### 🔁 Vòng học

- **Tự sửa trước**: câu có lỗi thì bạn gõ lại phần tô màu cho đúng; lỗi ngữ pháp luôn được ưu tiên hơn gợi ý dùng
  từ. App không hiện đáp án, chỉ cho 💡 vì sao sai, và đặt cạnh nhau 👂 người khác sẽ hiểu câu của bạn ra sao với
  🎯 ý cần nói. Sai một lần thì có thêm cấu trúc câu đúng. **👀 Xem đáp án** vẫn để ô sửa mở: phải tự gõ đúng mới xong.
- **Thẻ ôn**: chỉ lỗi ngữ pháp chính của mỗi tin thành thẻ, lỗi lặp lại thì cộng vào thẻ cũ. Mỗi thẻ được model kiểm
  tra lại ngầm, gọn lại và gắn với đoạn chat gốc.
- **Ôn bài**: mỗi lượt 5 thẻ, tối đa 10 thẻ mới mỗi ngày. Thẻ cụm từ cho ngữ cảnh chat và một chỗ trống; thẻ lỗi cho
  câu cần sửa và 🎯 ý cần nói. **💡 Gợi ý** mở dần từng chữ. Model chấm **Đúng / Gần đúng / Chưa đúng**; sai thì bạn
  sửa lại tới khi đúng. **Tiếp** chọn sẵn lịch ôn (Quên / Hơi khó / Nhớ rồi, giãn tới 60 ngày). **▾ Xem thêm** có
  giải thích, cách nói khác cùng ý và ví dụ.
- **Ôn trong hội thoại**: mỗi chủ đề gợi ý 1–2 cụm bạn đang học. Dùng đúng trong chat là ôn thành công.
- **Tổng kết buổi học**: những gì buổi học đã làm, lỗi cần nhớ, cụm đã lưu, và quiz 5 câu. App nhắc sau 20 phút.
- Tab **Lỗi**: loại lỗi bạn hay sai nhất, lọc theo loại, xoá lỗi không cần ôn.

#### 📈 Tiến bộ

- **Hôm nay**: chuỗi ngày học, lượt luyện, tỉ lệ câu đúng, lỗi tự sửa được, thời gian học. Huy hiệu và mốc gần đạt.
- **Năng lực thật**: lỗi trên 100 từ theo thời gian, và lỗi cũ có quay lại không.
- **Biểu đồ** 7 ngày đến toàn bộ thời gian: lượt luyện, thời gian học, độ dài câu, số thẻ, các loại lỗi, người bạn hay
  nói chuyện, giờ học trong ngày. Rê chuột hoặc chạm để xem số liệu.
- **Lịch học** cả năm và so sánh tuần này với tuần trước.

### Model và độ chính xác

Mỗi lượt gọi model hai lần song song: một lần để đồng nghiệp trả lời, một lần để sửa câu của bạn. Việc chạy nền (kiểm
tra thẻ, tin tự nhắn) chờ tới khi tin của bạn được trả lời xong. Prompt nằm trong `piix_talk/llm/`.

Đo bằng `uv run piix-talk-eval` trên máy Mac 24 GB, bộ 217 câu chat và 129 câu ôn (phần `dev` / phần `test` giữ
riêng):

| Model | Sửa câu chat | Chấm ôn | Thời gian (chat / ôn) | RAM |
| --- | :---: | :---: | :---: | :---: |
| `google/gemma-4-e4b` | 93% / 91% | 95% / 92% | 8.5s / 5s | 6.3 GB |
| `google/gemma-4-12b` 6bit | 97% / 98% | 95% / 94% | 15s / 12s | 9.8 GB |
| `google/gemma-4-26b-a4b-qat` | 98%¹ | 99%¹ | 7.8s / 4.2s¹ | 14.6 GB |

<sub>¹ Đo trên bộ cũ, dễ hơn (139 câu chat, 82 câu ôn). Trên máy 24 GB, model 26B phải dùng swap.</sub>

e4b báo lỗi oan khoảng 6–7% câu đúng, còn 12B gần như không. Bộ test có các lỗi khó (giới từ, câu hỏi gián tiếp,
borrow/lend), câu nhiều lỗi và câu đúng dễ bị bắt nhầm. Không câu test nào nằm trong prompt.

<details>
<summary><b>Tự đo độ chính xác</b></summary>

```bash
uv run piix-talk-eval                        # model đang chọn trong app
uv run piix-talk-eval --runs 3               # mỗi câu 3 lần, xem độ ổn định
uv run piix-talk-eval --split test --quiet   # phần giữ riêng: chỉ in tỉ lệ
uv run piix-talk-eval --checks off           # tắt các bước kiểm tra thêm (llm/profiles.py)
uv run piix-talk-eval --jobs 1               # từng câu một, đo đúng thời gian chờ
```

</details>

<details>
<summary><b>Cấu trúc mã nguồn</b></summary>

| Đường dẫn | Vai trò |
| --- | --- |
| `piix_talk/app.py` | App FastAPI, middleware chỉ cho máy local, lệnh `piix-talk` |
| `piix_talk/api/` | API JSON, mỗi mảng một router |
| `piix_talk/llm/` | Prompt, JSON schema và lời gọi model; `lmstudio.py` gọi LM Studio |
| `piix_talk/db/` | Schema SQLite, migration và query |
| `piix_talk/text.py`, `cast.py`, `progress.py` | Xử lý chữ, người và kênh, trang Tiến bộ |
| `piix_talk/evals/` | Bộ đo độ chính xác và câu mẫu |
| `piix_talk/static/` | Giao diện HTML/CSS/JS, không cần build; bản tiếng Anh ở `i18n/en.json` |
| `tests/` | Test chạy trên database tạm và một LM Studio giả |

</details>

### Quyền riêng tư và bảo mật

> [!IMPORTANT]
> App không có đăng nhập, nên đừng mở app ra mạng nội bộ hay internet.

- Hội thoại không rời khỏi máy: app chỉ gọi tới LM Studio, và địa chỉ đặt trong app phải là máy này hoặc mạng nội bộ.
- App chỉ nhận kết nối trên `127.0.0.1` và từ chối request ghi dữ liệu từ trang web khác.
- Trang web khác không nhúng được app vào khung (iframe), và app không tải gì từ máy chủ bên ngoài.

### Đóng góp

Issue và pull request đều được hoan nghênh. Trước khi mở pull request:

```bash
uv run ruff check piix_talk tests
uv run ruff format --check piix_talk tests
for f in piix_talk/static/js/*.js; do node --check "$f"; done
uv run pytest -q
```

Sửa prompt hay phần nào trong `llm/` thì chạy `uv run piix-talk-eval` trước và sau, rồi ghi cả hai kết quả vào pull
request. Prompt, câu test và ảnh chụp chỉ dùng dữ liệu tự soạn. Khi hành vi của app thay đổi, hãy cập nhật cả hai phần
của README.

<a id="liên-hệ"></a>

### Liên hệ

Theo dõi PIIX trên [piionix.com](https://piionix.com) để nhận các bài viết và dự án mã nguồn mở mới của nhóm. Qua
website, bạn cũng có thể gửi ý tưởng cho một dự án mã nguồn mở bạn muốn nhóm làm, hoặc góp ý cho nhóm.

Lỗi và đề xuất tính năng cho PIIX Talk thì mở [issue trên GitHub](https://github.com/PIIX-AI/piix_talk/issues) để mọi
người cùng theo dõi.

### Giấy phép

Phát hành theo giấy phép [MIT](LICENSE).

<p align="right"><a href="#piix-talk">↑ Về đầu trang</a></p>

---

<a id="english"></a>

## English

PIIX Talk helps Vietnamese speakers practise written English by chatting with AI coworkers in a Slack-like app. You
type in English and drop in Vietnamese where you do not know the words yet. Every message is corrected, mistakes
become review cards, and a progress page shows how you improve.

- 💬 **Chat like at work**: six coworkers with their own roles and tones, three group channels, unprompted messages and
  `@name` tags.
- ✍️ **Every sentence corrected**: the main mistake, a more natural sentence and an explanation in Vietnamese. You
  retype it right yourself.
- 🔁 **Review your own mistakes**: mistakes become spaced-repetition cards, with the chat they came from and what you
  meant.
- 📈 **See yourself improve**: your streak, mistakes per 100 words, and whether old mistakes come back.
- 🔒 **Private**: the model runs in [LM Studio](https://lmstudio.ai) and the data stays in a SQLite file on your
  computer.

### Support

⭐ **Find PIIX Talk useful? Click [Star](https://github.com/PIIX-AI/piix_talk) at the top right of the repo page.** It
takes a second, and every star helps more English learners find the app.

PIIX Talk is free and open source. If it helps you practise English, [a coffee on Ko-fi](https://ko-fi.com/piixteam)
gives the team more time to fix bugs, measure new models and add features. Support is voluntary: no feature is locked.

You can also support the team for free with a follow. The team also makes **Ông Kể Chuyện Giấy**, Vietnamese folk
tales told in handmade papercraft, on [TikTok](https://www.tiktok.com/@ongkechuyengiay) and
[YouTube](https://www.youtube.com/@ongkechuyengiay).

**Contents:** [Screenshots](#screenshots) · [Quick start](#quick-start) · [Configuration](#configuration) ·
[Features](#features) · [Models](#models-and-accuracy) · [Privacy](#privacy-and-security) ·
[Contributing](#contributing) · [Contact](#contact)

### Screenshots

![PIIX Talk: a direct message with a corrected sentence](docs/screenshots/en/chat.png)

| Group channel | Review |
| :---: | :---: |
| ![A group channel with several coworkers](docs/screenshots/en/channel.png) | ![A review card](docs/screenshots/en/review.png) |
| **Progress** | **Translate** |
| ![The progress page](docs/screenshots/en/progress.png) | ![The translate tab](docs/screenshots/en/translate.png) |

### Quick start

You need [uv](https://docs.astral.sh/uv/) and [LM Studio](https://lmstudio.ai) 0.4 or later.

1. In LM Studio, open **Developer** → **Start Server**.
2. Run the app:

   ```bash
   git clone https://github.com/PIIX-AI/piix_talk.git
   cd piix_talk
   uv sync
   uv run piix-talk
   ```

3. Open <http://127.0.0.1:8765>. Click the model button at the bottom of the sidebar to choose a model, or to
   download one LM Studio does not have yet.

The app only uses three models whose accuracy has been measured:

| Model | Size | Suits |
| --- | :---: | --- |
| `google/gemma-4-e4b` (default) | ~7 GB | 16 GB of RAM or more, fastest |
| `google/gemma-4-12b`, 6bit build | ~10 GB | 24 GB, corrects almost as well as 26B |
| `google/gemma-4-26b-a4b-qat` | ~16 GB | 32 GB or more, most accurate |

> [!TIP]
> For `gemma-4-12b`, select the **6bit** build in LM Studio's **My Models**. The app warns you when LM Studio serves
> another build.

### Configuration

Set environment variables, or copy `.env.example` to `.env` and edit it:

| Variable | Default | Meaning |
| --- | --- | --- |
| `LMSTUDIO_URL` | `http://127.0.0.1:1234/v1` | LM Studio address (also settable in the model dialog) |
| `PORT` | `8765` | Port of the app |
| `PIIX_TALK_DB` | `data/piix_talk.db` | SQLite file |
| `RELOAD` | | `1` to reload when the code changes |

A database from before the rename (`data/pii_talk.db`, or `PII_TALK_DB`) is still picked up.

### Features

#### 💬 People and channels

| Person | Role | Tone |
| --- | --- | --- |
| Sam | Close friend | Casual |
| Jordan | Teammate | Casual |
| Morgan | Manager | Formal |
| Alex | Tech lead | Casual |
| Priya | Client | Formal |
| Taylor | Interviewer | Formal |

- **Direct messages**: one thread per person. **New topic** starts the next topic, and the other person writes first.
- **Group channels**: #team-dev, #proj-acme (with the client) and #random. Members talk to each other, react to your
  messages and sometimes tag you with `@name`. Type `@` to tag them back, even someone outside the channel.
- **Coworkers write on their own**: they bring up an unfinished topic, start a new one in a direct message, and the
  channels get new messages. Click **👍** on the last message to end a topic. Direct messages and tags show a
  notification in the corner.
- **Home**: your streak, the cards due and three conversations to start today.
- **Support & contact** (bottom of the sidebar, and of the home page): support on Ko-fi, the team's TikTok and
  YouTube, and following PIIX on its website.
- **Name, status and pace** (click your name in the sidebar): the name coworkers tag; **Busy** or **Offline** to pause
  their messages; **Fast / Normal / Slow** pace, with what comes next and when.
- **Interface language**: the **EN** / **VI** button beside the PIIX Talk name. The model's explanations and
  translations are always in Vietnamese.

#### ✍️ Corrections

- Under each of your messages: the main mistake (wrong → right, explained in Vietnamese) and a **More natural**
  sentence. A correct sentence gets one line. Other mistakes and **Vietnamese → English** sit under **▾ Show more**.
  **↻** grades it again.
- **📐 Sentence pattern**: a reusable frame, such as `Can we push [something] back to [time]?`, with examples.
- **💡 Suggest**: three ways to reply (short, detailed, asking back) with their meaning. A pick goes into the box for
  you to edit; it is never sent for you.
- The **Vietnamese** switch shows or hides the translation of the AI's messages. **💡 Explain** gives a message's gist,
  idioms and slang. **🔊 Listen** reads aloud, and **+ Review** saves a sentence or phrase for review.
- **Translate** tab: type Vietnamese to see how to say it in English, with a casual and a formal version, or paste
  English to see what it means. Words and phrases worth learning have a **+ Review** button.

#### 🔁 The learning loop

- **Fix it yourself first**: when a sentence has a mistake, you retype the highlighted part; a grammar mistake always
  comes before a wording suggestion. The answer stays hidden: you get 💡 why it is wrong, and 👂 how others will read
  your sentence next to 🎯 what you mean. After one wrong try, the right sentence's pattern shows. **👀 Show answer**
  keeps the box open: you finish by typing it right.
- **Review cards**: only the main grammar mistake of each message becomes a card, and a repeated mistake counts on the
  old card. The model checks each card in the background, trims it and keeps the chat it came from.
- **Review**: rounds of 5 cards, at most 10 new cards a day. A phrase card shows the chat and a blank; a mistake card
  shows the sentence to fix and 🎯 what you mean. **💡 Suggest** reveals the answer word by word. The model grades
  **Correct / Almost / Not yet**; when wrong, you fix it until it is right. **Next** picks the schedule for you
  (Forgot / Hard / Got it, spacing up to 60 days). **▾ Show more** has the explanation, other ways to say it and
  examples.
- **Review in conversation**: each topic suggests 1–2 phrases you are learning. Using one right in chat counts as a
  review.
- **Session recap**: what the session did, mistakes to remember, saved phrases and a 5-question quiz. The app reminds
  you after 20 minutes.
- **Mistakes** tab: your most common kind of mistake, a filter by kind, and delete for the ones not worth reviewing.

#### 📈 Progress

- **Today**: your streak, practice turns, share of correct sentences, mistakes fixed yourself and study time. Badges
  and the next milestones.
- **Real skill**: mistakes per 100 words over time, and whether old mistakes come back.
- **Charts** from 7 days to all time: practice turns, study time, sentence length, cards, kinds of mistakes, who you
  talk to most and the time of day you study. Hover or tap for the numbers.
- **Calendar** of a year's study, and this week against last week.

### Models and accuracy

Each turn calls the model twice in parallel: once for the coworker's reply, once to correct your sentence. Background
work (checking cards, coworkers writing on their own) waits until your message has been answered. The prompts live in
`piix_talk/llm/`.

Measured with `uv run piix-talk-eval` on a 24 GB Mac, on 217 chat and 129 review cases (the `dev` part / the held-out
`test` part):

| Model | Chat corrections | Review grading | Time (chat / review) | RAM |
| --- | :---: | :---: | :---: | :---: |
| `google/gemma-4-e4b` | 93% / 91% | 95% / 92% | 8.5s / 5s | 6.3 GB |
| `google/gemma-4-12b` 6bit | 97% / 98% | 95% / 94% | 15s / 12s | 9.8 GB |
| `google/gemma-4-26b-a4b-qat` | 98%¹ | 99%¹ | 7.8s / 4.2s¹ | 14.6 GB |

<sub>¹ Measured on the older, easier set (139 chat, 82 review cases). On a 24 GB machine the 26B model has to
swap.</sub>

e4b flags about 6–7% of correct sentences, while 12B almost never does. The cases include hard mistakes
(prepositions, indirect questions, borrow/lend), sentences with several mistakes, and correct sentences that are easy
to flag by mistake. No test sentence appears in a prompt.

<details>
<summary><b>Measure accuracy yourself</b></summary>

```bash
uv run piix-talk-eval                        # the model chosen in the app
uv run piix-talk-eval --runs 3               # each case 3 times, to see how stable it is
uv run piix-talk-eval --split test --quiet   # the held-out part: rates only
uv run piix-talk-eval --checks off           # without the extra checks (llm/profiles.py)
uv run piix-talk-eval --jobs 1               # one case at a time, for the real wait
```

</details>

<details>
<summary><b>Project layout</b></summary>

| Path | Role |
| --- | --- |
| `piix_talk/app.py` | The FastAPI app, local-only middleware, the `piix-talk` command |
| `piix_talk/api/` | The JSON API, one router per area |
| `piix_talk/llm/` | Prompts, JSON schemas and model calls; `lmstudio.py` talks to LM Studio |
| `piix_talk/db/` | SQLite schema, migrations and queries |
| `piix_talk/text.py`, `cast.py`, `progress.py` | Text rules, people and channels, the progress page |
| `piix_talk/evals/` | The accuracy harness and its cases |
| `piix_talk/static/` | The HTML/CSS/JS interface, no build step; the English text is in `i18n/en.json` |
| `tests/` | Tests on a throwaway database and a fake LM Studio |

</details>

### Privacy and security

> [!IMPORTANT]
> There is no login, so do not expose the app to a network or the internet.

- Your conversations never leave your machine: the app only calls LM Studio, and an address set in the app must be
  this computer or your local network.
- It listens on `127.0.0.1` only and refuses writes from other websites.
- Other pages cannot show it in a frame, and it loads nothing from outside servers.

### Contributing

Issues and pull requests are welcome. Before opening a pull request:

```bash
uv run ruff check piix_talk tests
uv run ruff format --check piix_talk tests
for f in piix_talk/static/js/*.js; do node --check "$f"; done
uv run pytest -q
```

If you change a prompt or anything in `llm/` that affects the model's output, run `uv run piix-talk-eval` before and
after and put both results in the pull request. Prompts, test cases and screenshots use made-up data only. When the
app's behaviour changes, update both halves of this README.

### Contact

Follow PIIX on [piionix.com](https://piionix.com) to hear about the team's new articles and open-source projects.
Through the website you can also suggest an open-source project you would like the team to build, or send feedback.

For bugs and feature requests in PIIX Talk, open a [GitHub issue](https://github.com/PIIX-AI/piix_talk/issues) so
everyone can follow along.

### License

Released under the [MIT](LICENSE) license.

<p align="right"><a href="#piix-talk">↑ Back to top</a></p>
