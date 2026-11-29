"""
build_exe.py — Compiles JARVIS into a standalone executable and installer.

1. Runs PyInstaller with jarvis.spec to produce dist/JARVIS/JARVIS.exe
2. Copies plugin and action scripts into dist/JARVIS/ so dynamic loading works
3. Compiles installer.iss with Inno Setup (ISCC.exe) if installed, producing JarvisSetup.exe
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

def run(cmd, desc):
    print(f"\n▶ {desc}...")
    subprocess.run(cmd, check=True)

def main():
    print("=" * 60)
    print("  JARVIS STANDALONE EXECUTABLE & INSTALLER BUILDER")
    print("=" * 60)

    # 1. Ensure icon is in place
    ico_src = HERE / "config" / "jarvis.ico"
    ico_dst = HERE / "assets" / "jarvis.ico"
    if ico_src.exists() and not ico_dst.exists():
        ico_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ico_src, ico_dst)
        print(f"✔ Copied icon to {ico_dst}")

    # 2. Run PyInstaller
    spec_file = HERE / "jarvis.spec"
    if not spec_file.exists():
        print(f"❌ spec file {spec_file} not found!")
        sys.exit(1)

    run([sys.executable, "-m", "PyInstaller", str(spec_file), "--noconfirm"], "Building JARVIS with PyInstaller")

    dist_jarvis = HERE / "dist" / "JARVIS"
    if not (dist_jarvis / "JARVIS.exe").exists():
        print("❌ Build failed: JARVIS.exe was not created in dist/JARVIS/")
        sys.exit(1)

    # Ensure user-editable and data folders exist at root next to JARVIS.exe
    for d in ["plugins", "config", "assets", "memory"]:
        src = HERE / d
        if src.exists():
            shutil.copytree(src, dist_jarvis / d, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("*.py", "*.pyc", "__pycache__") if d == "memory" else None)
    print("✔ Synced plugins, config, assets, and memory to application root.")

    # Sanitize config/api_keys.json for clean distribution (fresh onboarding for new users)
    dist_config = dist_jarvis / "config" / "api_keys.json"
    if dist_config.exists():
        try:
            with open(dist_config, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            cfg["gemini_api_key"] = ""
            cfg["telegram_bot_token"] = ""
            cfg["telegram_chat_id"] = ""
            cfg["user_name"] = ""
            cfg["onboarding_completed"] = False
            cfg["first_meeting"] = True
            with open(dist_config, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=4)
            print("✔ Sanitized distribution configuration (fresh onboarding enabled).")
        except Exception as e:
            print(f"⚠️  Config sanitize note: {e}")

    # Ensure memory starts completely blank and clean for the new user
    dist_mem = dist_jarvis / "memory"
    for private_file in ["long_term.json", "knowledge.db", "face_profiles.json", "cloud_vault.key", "routines.json", "telemetry.json"]:
        p = dist_mem / private_file
        if p.exists():
            p.unlink(missing_ok=True)
    print("✔ Cleared private developer memory for clean first-run install.")

    print("\n✔ PyInstaller build finished successfully!")
    print(f"  Executable location: {dist_jarvis / 'JARVIS.exe'}")

    # 3. Check for Inno Setup (ISCC.exe)
    iscc_candidates = [
        shutil.which("iscc"),
        shutil.which("ISCC.exe"),
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Inno Setup 7" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Inno Setup 7" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("LocalAppData", "")) / "Programs" / "Inno Setup 7" / "ISCC.exe",
        Path(os.environ.get("LocalAppData", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
    ]
    iscc = next((Path(p) for p in iscc_candidates if p and Path(p).is_file()), None)

    iss_file = HERE / "installer.iss"
    if iscc and iss_file.exists():
        print(f"\n✔ Found Inno Setup compiler: {iscc}")
        run([str(iscc), str(iss_file)], "Compiling JarvisSetup.exe installer")
        setup_exe = HERE / "dist_installer" / "JarvisSetup.exe"
        if setup_exe.exists():
            size_mb = setup_exe.stat().st_size / (1024 * 1024)
            print("\n" + "=" * 60)
            print(f"🎉 SUCCESS! Installer created: {setup_exe} ({size_mb:.1f} MB)")
            print("=" * 60)
    else:
        print("\nℹ️  Inno Setup Compiler (ISCC.exe) was not found in standard paths.")
        print("   To create the single JarvisSetup.exe installer (like Torvis):")
        print("   1. Download Inno Setup (free): https://jrsoftware.org/isdl.php")
        print("   2. Open 'installer.iss' in Inno Setup and press 'Compile' (F9)")
        print(f"   Or run: ISCC.exe installer.iss")
        print(f"\n✔ Your standalone application folder is ready at: {dist_jarvis}")

if __name__ == "__main__":
    main()
