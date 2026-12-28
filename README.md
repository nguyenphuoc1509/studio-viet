# Studio Việt

Bộ công cụ chạy **100% trên máy tính cá nhân** dành cho người làm nội dung video tiếng Việt:

- **Săn đề tài hot** từ mạng xã hội Trung Quốc (Douyin, Weibo, Bilibili, Zhihu, Kuaishou, Baidu, Toutiao…), dịch tiêu đề sang tiếng Việt, chấm điểm và lọc theo ngách.
- **Clone giọng tiếng Việt** từ một đoạn mẫu 3–8 giây (VieNeu-TTS) và đọc bài dài tự nhiên, có phụ đề `.srt`.
- **Thuyết minh & Vietsub** cho video bạn có quyền sử dụng: nhận dạng lời nói, dịch, đọc thuyết minh bằng giọng clone, tách lời gốc giữ nhạc nền, gắn phụ đề.
- **Ứng dụng desktop** (Electron) gộp tất cả, có trình duyệt Douyin tích hợp để xem đề tài ngay trong ứng dụng.

> Studio Việt chỉ lấy tiêu đề và độ hot công khai để nghiên cứu đề tài. Phần mềm **không** có chức năng tải video từ nền tảng. Hãy chỉ thuyết minh/vietsub video của bạn, video đã được chủ sở hữu cho phép, hoặc video có giấy phép cho dùng lại.

## Cấu trúc

| Thư mục | Chức năng |
| --- | --- |
| [`VoiceAI-Local/`](VoiceAI-Local) | Clone giọng và đọc văn bản dài bằng VieNeu-TTS: chuẩn hóa số/ngày/đơn vị tiếng Việt, tự kiểm tra lỗi đọc bằng PhoWhisper, ngắt nghỉ tự nhiên, cân âm lượng, xuất `.wav` + `.srt` |
| [`SanDeTai-TQ/`](SanDeTai-TQ) | Quét bảng hot công khai qua [DailyHotApi](https://github.com/imsyy/DailyHotApi), dịch Trung → Việt offline, chấm điểm (mới, leo hạng, bền vững, đúng ngách), xuất Excel/HTML/JSON |
| [`StudioViet/`](StudioViet) | Giao diện web (Gradio) và ứng dụng desktop (Electron): đề tài hot, Douyin tích hợp, thuyết minh & vietsub, quản lý ý tưởng |

## Yêu cầu

- Windows 10/11, card NVIDIA (thiết kế cho RTX 3070 Ti 8 GB), RAM 16 GB trở lên
- Kết nối mạng ở lần cài đầu để tải model (khoảng 6–8 GB tổng cộng)
- Các bộ cài tự cài Git, [uv](https://github.com/astral-sh/uv), Node.js, ffmpeg và [Ollama](https://ollama.com) qua `winget` nếu máy chưa có

## Cài đặt

Clone repo về một thư mục (ví dụ `Documents`), **giữ nguyên ba thư mục cạnh nhau**, rồi chạy theo thứ tự:

```bat
git clone https://github.com/nguyenphuoc1509/studio-viet.git
cd studio-viet
VoiceAI-Local\1_CaiDat.bat
SanDeTai-TQ\1_CaiDat.bat
StudioViet\1_CaiDat.bat
```

Đã cài từ trước, chỉ thêm trình chỉnh sửa Remotion: `StudioViet\9_CaiRemotion.bat`.

Mở ứng dụng: `StudioViet\3_MoStudioDesktop.bat` (hoặc bản web: `StudioViet\2_MoStudio.bat` → http://127.0.0.1:7861).

Hướng dẫn chi tiết bằng tiếng Việt nằm trong file `HUONG_DAN.txt` của từng thư mục.

## Quy trình làm một video

1. **Đề tài hot** → lọc theo ngách → xem trên Douyin ngay trong ứng dụng → ★ lưu ý tưởng.
2. Tự nghiên cứu và viết kịch bản tiếng Việt → `VoiceAI-Local\3_DocVanBanDai.bat` đọc bằng giọng của bạn.
3. Với video đã được cấp phép: **Thuyết minh** → Bước 1 nhận dạng & dịch (sửa bản dịch trong bảng) → Bước 2 xuất MP4 có thuyết minh và phụ đề → (tùy chọn) Bước 3 mở bản dựng trong **Remotion Studio** để xem lại, sửa từng câu Vietsub/thuyết minh trên dòng thời gian rồi xuất lại.

## Công nghệ và giấy phép bên thứ ba

Repo này chỉ chứa mã của Studio Việt. Các thành phần dưới đây được tải về khi cài đặt và theo giấy phép riêng của chúng:

| Thành phần | Dùng cho |
| --- | --- |
| [VieNeu-TTS](https://github.com/pnnbao97/VieNeu-TTS) | Clone giọng tiếng Việt |
| [PhoWhisper](https://huggingface.co/vinai/PhoWhisper-small) | Tự kiểm tra lỗi đọc |
| [Whisper large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) | Nhận dạng lời nói |
| [Qwen3](https://ollama.com/library/qwen3) qua Ollama | Dịch thuyết minh |
| [opus-mt-zh-vi](https://huggingface.co/Helsinki-NLP/opus-mt-zh-vi) | Dịch tiêu đề / dịch dự phòng |
| [Demucs](https://github.com/facebookresearch/demucs) | Tách lời và nhạc nền |
| [Remotion](https://www.remotion.dev) | Trình chỉnh sửa và xuất bản dựng ở Bước 3 (giấy phép Remotion: miễn phí cho cá nhân và nhóm nhỏ) |
| [DailyHotApi](https://github.com/imsyy/DailyHotApi) | Bảng hot công khai |
| [Gradio](https://github.com/gradio-app/gradio), [Electron](https://github.com/electron/electron), [ffmpeg](https://ffmpeg.org) | Giao diện, ứng dụng desktop, xử lý video |

## Sử dụng có trách nhiệm

- Chỉ clone giọng của bạn hoặc người đã đồng ý; ghi “Giọng đọc AI” khi giọng AI mô phỏng người thật.
- Chỉ thuyết minh/vietsub video bạn có quyền sử dụng; giữ lại bằng chứng cấp phép.
- Tuân thủ điều khoản của từng nền tảng khi xem nội dung qua trình duyệt tích hợp.

## Giấy phép

[MIT](LICENSE) © 2026 nguyenphuoc1509
