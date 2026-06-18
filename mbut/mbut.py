import sys
import os
import json
import glob
from datetime import datetime
from google import genai
from google.genai import types
from google.genai.errors import APIError  # Buat nangkep error limit 429
from dotenv import load_dotenv

# Load file .env langsung pas script pertama kali berjalan
load_dotenv()

# Direktori tempat nyimpen semua history chat biar ga berantakan
HISTORY_DIR = "chat_histories"
if not os.path.exists(HISTORY_DIR):
    os.makedirs(HISTORY_DIR)

# File aktif default saat ini
CURRENT_SESSION_FILE = os.path.join(HISTORY_DIR, "session_active.json")

# Daftar model cadangan (diurutkan dari yang paling ideal)
AVAILABLE_MODELS = ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-1.5-flash"]

def load_history(filepath=CURRENT_SESSION_FILE):
    """Fungsi buat ngambil memori dari file JSON tertentu"""
    if os.path.exists(filepath):
        try:
            with open(filepath, "r") as f:
                return json.load(f)
        except:
            return []
    return []

def save_history(history_data, filepath=CURRENT_SESSION_FILE):
    """Fungsi buat nyimpen memori ke file JSON tertentu"""
    with open(filepath, "w") as f:
        json.dump(history_data, f, indent=4)

def list_sessions():
    """Fungsi buat ngelist semua file history yang ada di folder"""
    files = glob.glob(os.path.join(HISTORY_DIR, "*.json"))
    if not files:
        print("[-] Belum ada history chat yang tersimpan, Rin.")
        return []
    
    print("\n=== DAFTAR HISTORY CHAT LU ===")
    sessions = []
    # Urutkan berdasarkan waktu modifikasi (paling baru di bawah)
    files.sort(key=os.path.getmtime)
    
    for idx, file in enumerate(files, 1):
        name = os.path.basename(file)
        # Kasih tanda buat session yang lagi aktif sekarang
        status = " (ACTIVE)" if file == CURRENT_SESSION_FILE else ""
        print(f"[{idx}] {name}{status}")
        sessions.append(file)
    print("=============================\n")
    return sessions

def stream_color_printer(response_stream):
    """Fungsi pembagi warna real-time khusus mode streaming text (Semua Terminology = Kuning)"""
    in_highlight = False  # True = Teks highlight Kuning (\033[93m)
    full_text = ""
    first_chunk = True
    
    for chunk in response_stream:
        text_chunk = chunk.text
        if not text_chunk:
            continue
            
        full_text += text_chunk
        
        # Pas data pertama kali dateng, langsung timpa teks loading dengan "Mbut: "
        if first_chunk:
            print("\r\033[K\033[97mMbut: ", end="", flush=True)
            first_chunk = False
        
        # Cek karakter satu per satu yang masuk dari Google
        for char in text_chunk:
            if char in ("`", "*"):
                if in_highlight:
                    print("\033[97m", end="", flush=True)  # Balik ke Putih
                    in_highlight = False
                else:
                    print("\033[93m", end="", flush=True)  # Switch ke Kuning
                    in_highlight = True
                continue  # Karakter penanda dilewati
                
            print(char, end="", flush=True)
            
    print("\033[0m\n")  # Reset warna total ke default shell di akhir baris
    return full_text

def get_chat_response_with_fallback(client, gemini_history, waktu_sekarang, user_input):
    """Fungsi sakti buat nyoba berbagai model kalau model utama kena limit 429"""
    for model_name in AVAILABLE_MODELS:
        try:
            # Sesi Chat dengan instruksi format pemisah warna yang presisi
            chat_session = client.chats.create(
                model=model_name,
                history=gemini_history,
                config=types.GenerateContentConfig(
                    system_instruction=(
                        f"Kamu adalah AI asisten pribadi Erine. Hari ini adalah {waktu_sekarang}. "
                        "Gaya bicaramu harus gaul, santai, persuasif, dan memakai bahasa anak tongkrongan/IT Jakarta. "
                        "Gunakan panggilan seperti 'beb', 'Rin', 'bub' agar akrab. "
                        "Jangan kaku! Gunakan istilah IT/Linux yang relevan jika suasananya pas.\n\n"
                        "ATURAN TAMPILAN, NEWLINE, & STRUKTUR TEKS WAJIB:\n"
                        "1. Jawaban kamu HARUS sangat terstruktur, rapi, dan scannable seperti tampilan log CLI yang bersih. JANGAN PERNAH menumpuk teks menjadi satu paragraf panjang.\n"
                        "2. WAJIB gunakan double newline (\\n\\n) untuk memisahkan setiap bagian! Berikan jeda baris kosong yang tegas antara kalimat pembuka, daftar poin utama, dan kalimat penutup.\n"
                        "3. Setiap poin penjelasan atau daftar baris baru harus ditulis secara vertikal ke bawah (menggunakan penomoran atau list), bukan digabung ke samping.\n"
                        "4. Kamu WAJIB membungkus setiap terminology dengan tanda BACKTICK tunggal (`) atau BINTANG tunggal (*) agar sistem bisa mewarnainya menjadi KUNING. "
                        "Hal ini berlaku untuk: Istilah IT, perintah terminal, kode skrip, Alamat IP, MAC Address, nama file/config, terminology non-IT, singkatan/kepanjangan, tahun, tanggal, dan nama tokoh/pencipta."
                    )
                )
            )
            # Coba tembak stream
            return chat_session.send_message_stream(user_input)
            
        except APIError as e:
            # Jika error-nya karena limit kuota habis (429), kita skip ke model berikutnya
            if e.code == 429:
                print(f"\r\033[K[!] Model `{model_name}` limit, beralih ke model cadangan...", end="", flush=True)
                continue
            else:
                raise e
                
    # Kalau semua model di list udah abis dicoba dan gagal semua
    raise Exception("Semua model gratisan Google lagi sibuk/habis kuota, Rin! Coba ganti API Key di .env.")

def main():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("[-] Error: 404 .env!")
        return

    client = genai.Client(api_key=api_key)
    print("[+] Bentar, lagi manggil mbut.")
    print("[+] Note: Cache ~/project/mbut. \n")

    saved_chats = load_history()

    gemini_history = []
    for chat in saved_chats:
        gemini_history.append(
            types.Content(
                role=chat["role"],
                parts=[types.Part.from_text(text=chat["text"])]
            )
        )

    waktu_sekarang = datetime.now().strftime("%A, %d %B %Y")

    # =========================================================================
    # KONDISI A: JIKA KETIK ARGUMEN LANGSUNG DI TERMINAL
    # =========================================================================
    if len(sys.argv) > 1:
        user_input = " ".join(sys.argv[1:])
        try:
            print("\033[97mMbut: bentar, lagi tanya GPT/Claude.\033[0m", end="", flush=True)
            
            # Panggil fungsi fallback rotasi model
            response_stream = get_chat_response_with_fallback(client, gemini_history, waktu_sekarang, user_input)
            raw_text = stream_color_printer(response_stream)
            
            saved_chats.append({"role": "user", "text": user_input})
            saved_chats.append({"role": "model", "text": raw_text})
            save_history(saved_chats)
        except Exception as e:
            print(f"\n[-] Error di Kondisi A: {e}\n")
        return

    # =========================================================================
    # KONDISI B: JIKA HANYA KETIK 'mbut' (Mode Interaktif Looping)
    # =========================================================================
    while True:
        user_input = input("Lu: ")
        if user_input.lower() == 'exit':
            print("Cya!")
            break
            
        # --- COMMAND 1: BIKIN CHAT BARU (ARSIP CHAT LAMA) ---
        if user_input.lower() in ['clear', 'new', 'reset']:
            if saved_chats:
                # Arsipkan chat yang ada sekarang pake nama timestamp biar ga ilang
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                archive_file = os.path.join(HISTORY_DIR, f"chat_{timestamp}.json")
                save_history(saved_chats, archive_file)
                print(f"[+] Chat lama berhasil diarsip ke: `{archive_file}`")
            
            saved_chats = []         
            gemini_history = []      
            save_history(saved_chats) # Kosongkan session_active.json
            print("[+] \033[93mSesi baru dimulai!\033[0m Token fresh lagi beb.\n")
            continue

        # --- COMMAND 2: LIHAT DAFTAR HISTORY CHAT ---
        if user_input.lower() == 'list':
            list_sessions()
            continue

        # --- COMMAND 3: BALIK KE HISTORY LAMA ---
        if user_input.lower() == 'load':
            sessions = list_sessions()
            if not sessions:
                continue
            try:
                pilihan = input("Pilih nomor history yang mau di-load: ")
                idx = int(pilihan) - 1
                if 0 <= idx < len(sessions):
                    # Simpan dulu session active saat ini ke archive sebelum ditimpa (biar ga ilang)
                    if saved_chats and CURRENT_SESSION_FILE != sessions[idx]:
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        archive_file = os.path.join(HISTORY_DIR, f"chat_autosave_{timestamp}.json")
                        save_history(saved_chats, archive_file)
                    
                    # Load file yang dipilih
                    target_file = sessions[idx]
                    saved_chats = load_history(target_file)
                    
                    # Rebuild memory LLM di RAM
                    gemini_history = []
                    for chat in saved_chats:
                        gemini_history.append(
                            types.Content(
                                role=chat["role"],
                                parts=[types.Part.from_text(text=chat["text"])]
                            )
                        )
                    
                    # Jadikan file ini sebagai session_active default
                    save_history(saved_chats, CURRENT_SESSION_FILE)
                    print(f"[+] \033[92mBerhasil pindah sesi!\033[0m Sekarang pake history dari `{os.path.basename(target_file)}`.\n")
                else:
                    print("[-] Nomor ga valid, Rin.\n")
            except ValueError:
                print("[-] Masukin angka yang bener dong, beb.\n")
            continue

        # --- COMMAND 4: FITUR HAPUS HISTORY (DELETE) ---
        if user_input.lower() == 'delete':
            sessions = list_sessions()
            if not sessions:
                continue
            try:
                pilihan = input("Pilih nomor history yang mau DIHAPUS PERMANEN: ")
                idx = int(pilihan) - 1
                if 0 <= idx < len(sessions):
                    target_file = sessions[idx]
                    
                    # Handler khusus jika user menghapus file yang lagi aktif dipakai
                    if target_file == CURRENT_SESSION_FILE:
                        os.remove(target_file)
                        saved_chats = []
                        gemini_history = []
                        print("[+] \033[91mSesi aktif lu dihapus!\033[0m Sekarang context otomatis kosong / fresh baru.\n")
                    else:
                        os.remove(target_file)
                        print(f"[+] \033[92mSukses!\033[0m File `{os.path.basename(target_file)}` berhasil di-purge.\n")
                else:
                    print("[-] Angka yang lu masukin di luar jangkauan log, Rin.\n")
            except ValueError:
                print("[-] Masukin format nomor indeks integer yang bener, beb.\n")
            except Exception as e:
                print(f"[-] Gagal delete file: {e}\n")
            continue
            
        if not user_input.strip():
            continue

        try:
            print("\033[97mMbut: bentar, lagi tanya GPT/Claude.\033[0m", end="", flush=True)
            
            # Panggil fungsi fallback rotasi model
            response_stream = get_chat_response_with_fallback(client, gemini_history, waktu_sekarang, user_input)
            raw_text = stream_color_printer(response_stream)

            # Masukin input terbaru ke list lokal buat disimpan ke file json
            saved_chats.append({"role": "user", "text": user_input})
            saved_chats.append({"role": "model", "text": raw_text})
            
            # Update gemini_history di RAM biar chat saat ini tetep nyambung back-to-back
            gemini_history.append(types.Content(role="user", parts=[types.Part.from_text(text=user_input)]))
            gemini_history.append(types.Content(role="model", parts=[types.Part.from_text(text=raw_text)]))
            
            save_history(saved_chats)

        except Exception as e:
            print(f"\n[-] Error di Kondisi B: {e}\n")

if __name__ == "__main__":
    main()