import os
import re
import asyncio
import yt_dlp
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
from concurrent.futures import ThreadPoolExecutor
import logging
import time

# ==================== CẤU HÌNH ====================
TOKEN = "8676862389:AAG9oH701TeJfOJaU2x2bTMyIihXHjkfDpY"

DOWNLOAD_FOLDER = "downloads"
MAX_WORKERS = 10  # Tăng số luồng để tải nhiều video cùng lúc

if not os.path.exists(DOWNLOAD_FOLDER):
    os.makedirs(DOWNLOAD_FOLDER)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
executor = ThreadPoolExecutor(max_workers=MAX_WORKERS)

# ==================== MENU ====================
def get_main_menu():
    menu = [
        ["🎬 Tải 1 Video TikTok"],
        ["📥 Tải 100 Video từ User"],
        ["ℹ️ Hướng dẫn"]
    ]
    return ReplyKeyboardMarkup(menu, resize_keyboard=True)

# ==================== HÀM TIỆN ÍCH ====================
def extract_video_id(url):
    """Lấy ID video từ URL"""
    patterns = [r'/video/(\d+)', r'/photo/(\d+)', r'(\d{19})']
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return str(hash(url))[:10]

def format_number(num):
    """Format số đẹp"""
    try:
        num = int(num)
        if num > 1_000_000:
            return f"{num/1_000_000:.1f}M"
        elif num > 1_000:
            return f"{num/1_000:.1f}K"
        return str(num)
    except:
        return "0"

def clean_filename(text):
    """Làm sạch tên file"""
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[-\s]+', '_', text)
    return text[:50]

# ==================== TẢI 1 VIDEO TIKTOK ====================
def download_single_tiktok(url):
    """Tải một video TikTok"""
    try:
        # Chuyển link ảnh sang video nếu cần
        if '/photo/' in url:
            url = url.replace('/photo/', '/video/')
            logger.info(f"📸 Chuyển ảnh → video: {url}")
        
        # Cấu hình tối ưu
        ydl_opts = {
            'format': 'best[ext=mp4]/best',
            'outtmpl': f'{DOWNLOAD_FOLDER}/%(id)s.%(ext)s',
            'quiet': True,
            'no_warnings': True,
            'socket_timeout': 15,
        }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
            
            if os.path.exists(filename):
                size = os.path.getsize(filename) / (1024 * 1024)
                title = info.get('title', '')
                uploader = info.get('uploader', '')
                
                caption = f"🎬 TikTok"
                if title:
                    caption += f"\n📌 {title[:100]}"
                if uploader:
                    caption += f"\n👤 {uploader}"
                if info.get('like_count'):
                    caption += f"\n❤️ {format_number(info['like_count'])}"
                if info.get('view_count'):
                    caption += f"\n👁️ {format_number(info['view_count'])}"
                caption += f"\n📦 {size:.1f}MB"
                
                return filename, caption
    except Exception as e:
        logger.error(f"Lỗi tải video: {e}")
    return None, None

# ==================== LẤY DANH SÁCH VIDEO TỪ USERNAME ====================
def get_user_videos(username, limit=100):
    """Lấy danh sách video mới nhất từ username TikTok"""
    try:
        username = username.replace("@", "")
        url = f"https://www.tiktok.com/@{username}"
        
        logger.info(f"🔍 Đang lấy video từ user: {username}")
        
        # Cấu hình để lấy danh sách video
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'extract_flat': True,  # Chỉ lấy thông tin, không tải video
            'force_generic_extractor': False,
            'socket_timeout': 20,
        }
        
        videos = []
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            
            if info and 'entries' in info:
                entries = info['entries']
                logger.info(f"📋 Tìm thấy {len(entries)} video")
                
                for idx, entry in enumerate(entries[:limit]):
                    if entry and entry.get('id'):
                        video_url = f"https://www.tiktok.com/@{username}/video/{entry['id']}"
                        title = entry.get('title', '')
                        duration = entry.get('duration', 0)
                        view_count = entry.get('view_count', 0)
                        
                        videos.append({
                            'url': video_url,
                            'title': title,
                            'id': entry['id'],
                            'duration': duration,
                            'views': view_count,
                            'index': idx + 1
                        })
                        
                        logger.info(f"  {idx+1}. Video {entry['id']}")
        
        return videos
        
    except Exception as e:
        logger.error(f"Lỗi lấy danh sách video: {e}")
        return []

# ==================== TẢI NHIỀU VIDEO SONG SONG ====================
def download_multiple_videos(video_list, max_videos=10):
    """Tải nhiều video cùng lúc"""
    results = []
    total = min(len(video_list), max_videos)
    
    logger.info(f"⚡ Bắt đầu tải {total} video song song...")
    
    def download_one(video_info):
        try:
            url = video_info['url']
            index = video_info['index']
            
            # Cấu hình tối ưu cho tải nhanh
            ydl_opts = {
                'format': 'best[ext=mp4]/best',
                'outtmpl': f'{DOWNLOAD_FOLDER}/%(id)s.%(ext)s',
                'quiet': True,
                'no_warnings': True,
                'socket_timeout': 30,
            }
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                filename = ydl.prepare_filename(info)
                
                if os.path.exists(filename):
                    size = os.path.getsize(filename) / (1024 * 1024)
                    title = info.get('title', '')[:50]
                    
                    return {
                        'file_path': filename,
                        'title': title,
                        'size': size,
                        'index': index,
                        'success': True
                    }
        except Exception as e:
            logger.error(f"Lỗi video {video_info['index']}: {e}")
        
        return {'index': video_info['index'], 'success': False}
    
    # Tải song song với ThreadPool
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [pool.submit(download_one, video) for video in video_list[:max_videos]]
        
        for future in futures:
            result = future.result()
            if result and result.get('success'):
                results.append(result)
    
    logger.info(f"✅ Đã tải xong {len(results)}/{total} video")
    return results

# ==================== HANDLERS ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "⚡ *TIKTOK DOWNLOADER PRO*\n\n"
        "✨ Tính năng:\n"
        "• Tải 1 video nhanh (2-3 giây)\n"
        "• Tải 100 video mới nhất từ username\n"
        "• Tải song song siêu tốc\n\n"
        "📤 Chọn chức năng bên dưới:",
        reply_markup=get_main_menu(),
        parse_mode='Markdown'
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    
    # Xử lý menu chính
    if text == "🎬 Tải 1 Video TikTok":
        context.user_data['mode'] = 'single'
        await update.message.reply_text(
            "📎 Gửi link TikTok (video hoặc ảnh):\n\n"
            "Ví dụ:\n"
            "• tiktok.com/@user/video/123\n"
            "• tiktok.com/@user/photo/456"
        )
        return
        
    elif text == "📥 Tải 100 Video từ User":
        context.user_data['mode'] = 'user'
        await update.message.reply_text(
            "👤 Gửi username TikTok:\n\n"
            "Ví dụ:\n"
            "• therock\n"
            "• i.big.time.rush\n"
            "• @username (có @ hoặc không)"
        )
        return
        
    elif text == "ℹ️ Hướng dẫn":
        await update.message.reply_text(
            "📌 *HƯỚNG DẪN*\n\n"
            "*1. Tải 1 video:*\n"
            "• Chọn '🎬 Tải 1 Video TikTok'\n"
            "• Gửi link bất kỳ\n"
            "• Nhận video sau 2-3 giây\n\n"
            "*2. Tải 100 video từ user:*\n"
            "• Chọn '📥 Tải 100 Video từ User'\n"
            "• Gửi username (vd: therock)\n"
            "• Bot sẽ:\n"
            "  - Lấy 100 video mới nhất\n"
            "  - Hỏi bạn muốn tải bao nhiêu\n"
            "  - Tải song song siêu tốc\n"
            "  - Gửi lần lượt về Telegram",
            parse_mode='Markdown'
        )
        return
    
    # Xử lý tải 1 video
    if context.user_data.get('mode') == 'single':
        if 'tiktok.com' not in text:
            await update.message.reply_text("❌ Vui lòng gửi link TikTok hợp lệ")
            return
        
        msg = await update.message.reply_text("⚡ Đang tải siêu tốc...")
        
        loop = asyncio.get_event_loop()
        file_path, caption = await loop.run_in_executor(executor, download_single_tiktok, text)
        
        if file_path:
            await msg.delete()
            with open(file_path, 'rb') as f:
                await update.message.reply_video(
                    video=f,
                    caption=caption,
                    supports_streaming=True
                )
            os.remove(file_path)
            
            await update.message.reply_text(
                "✅ Xong! Chọn tiếp:",
                reply_markup=get_main_menu()
            )
        else:
            await msg.edit_text("❌ Không thể tải video")
            context.user_data.clear()
            await start(update, context)
    
    # Xử lý tải từ username
    elif context.user_data.get('mode') == 'user':
        # Làm sạch username
        username = text.replace('@', '').strip()
        
        if not username:
            await update.message.reply_text("❌ Vui lòng gửi username hợp lệ")
            return
        
        msg = await update.message.reply_text(f"🔍 Đang lấy video từ @{username}...")
        
        # Lấy danh sách video
        loop = asyncio.get_event_loop()
        videos = await loop.run_in_executor(executor, get_user_videos, username, 100)
        
        if not videos:
            await msg.edit_text(f"❌ Không tìm thấy video nào từ @{username}")
            context.user_data.clear()
            await start(update, context)
            return
        
        total_videos = len(videos)
        await msg.edit_text(
            f"📋 Tìm thấy {total_videos} video mới nhất từ @{username}\n\n"
            f"📊 Thông tin:\n"
            f"• Video đầu: {videos[0]['title'][:50]}...\n"
            f"• Video cuối: {videos[-1]['title'][:50]}...\n\n"
            f"❓ Bạn muốn tải bao nhiêu video?\n"
            f"(Nhập số từ 1-{min(20, total_videos)}, 'all' để tải tất cả)"
        )
        
        context.user_data['videos'] = videos
        context.user_data['mode'] = 'select_count'
        return
    
    # Xử lý chọn số lượng video
    elif context.user_data.get('mode') == 'select_count':
        videos = context.user_data.get('videos', [])
        
        if not videos:
            await update.message.reply_text("❌ Hết phiên, vui lòng thử lại")
            context.user_data.clear()
            await start(update, context)
            return
        
        # Xác định số lượng
        count = 0
        if text.lower() == 'all':
            count = min(20, len(videos))  # Giới hạn 20 video tránh timeout
        else:
            try:
                count = int(text)
                count = max(1, min(count, 20, len(videos)))
            except:
                await update.message.reply_text("❌ Vui lòng nhập số hợp lệ (1-20 hoặc 'all')")
                return
        
        # Bắt đầu tải
        msg = await update.message.reply_text(f"⚡ Đang tải {count} video song song...")
        
        selected_videos = videos[:count]
        
        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(executor, download_multiple_videos, selected_videos, count)
        
        await msg.delete()
        
        if results:
            success_count = len(results)
            await update.message.reply_text(f"✅ Đã tải xong {success_count}/{count} video, đang gửi về...")
            
            # Gửi từng video
            sent = 0
            for result in sorted(results, key=lambda x: x['index']):
                try:
                    with open(result['file_path'], 'rb') as f:
                        caption = f"🎬 Video {result['index']}/{count}\n📌 {result['title']}\n📦 {result['size']:.1f}MB"
                        await update.message.reply_video(
                            video=f,
                            caption=caption,
                            supports_streaming=True
                        )
                    os.remove(result['file_path'])
                    sent += 1
                    
                    # Delay nhẹ giữa các video
                    if sent < success_count:
                        await asyncio.sleep(1)
                        
                except Exception as e:
                    logger.error(f"Lỗi gửi video: {e}")
            
            await update.message.reply_text(
                f"✅ Đã gửi {sent}/{success_count} video thành công!\n"
                f"📁 Từ username: @{videos[0]['url'].split('/')[-2]}",
                reply_markup=get_main_menu()
            )
        else:
            await update.message.reply_text("❌ Không tải được video nào")
        
        context.user_data.clear()
    
    else:
        await start(update, context)

# ==================== MAIN ====================
def main():
    print("="*60)
    print("⚡ TIKTOK DOWNLOADER PRO - TẢI 100 VIDEO")
    print("="*60)
    print(f"🔑 Token: {TOKEN[:10]}...")
    print(f"⚡ Threads: {MAX_WORKERS} (tải song song)")
    print(f"📁 Thư mục: {DOWNLOAD_FOLDER}")
    print("="*60)
    print("📌 TÍNH NĂNG:")
    print("• Tải 1 video siêu tốc (2-3 giây)")
    print("• Tải 100 video mới nhất từ username")
    print("• Tải song song nhiều video cùng lúc")
    print("="*60)
    print("✅ Bot đã sẵn sàng!")
    print("📝 Nhấn Ctrl+C để dừng\n")
    
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    try:
        app.run_polling(drop_pending_updates=True)
    except KeyboardInterrupt:
        print("\n👋 Tạm biệt!")
        executor.shutdown(wait=False)

if __name__ == "__main__":
    main()