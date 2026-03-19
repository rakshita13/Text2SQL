#!/usr/bin/env python3
"""
Quick fix for OpenAI library compatibility
Run this to fix the OpenAI API version issue
"""

import subprocess
import sys

def fix_openai_version():
    """Fix OpenAI library version for compatibility"""
    print("🔧 Fixing OpenAI library compatibility...")
    
    try:
        # Option 1: Try to install the legacy version that works with existing code
        print("📦 Installing compatible OpenAI version...")
        subprocess.check_call([sys.executable, '-m', 'pip', 'install', 'openai==0.28'])
        print("✅ Successfully installed OpenAI v0.28 (legacy compatible)")
        
        # Test the installation
        try:
            import openai
            print(f"✅ OpenAI library version: {openai.__version__}")
            print("🎉 OpenAI is now compatible with the migration script!")
            return True
            
        except ImportError as e:
            print(f"❌ Import test failed: {e}")
            return False
            
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed to install OpenAI v0.28: {e}")
        
        # Option 2: Try installing the latest version
        try:
            print("🔄 Trying to install latest OpenAI version...")
            subprocess.check_call([sys.executable, '-m', 'pip', 'install', '--upgrade', 'openai'])
            print("✅ Installed latest OpenAI version")
            print("ℹ️  The migration script has been updated to handle both old and new OpenAI API versions")
            return True
            
        except subprocess.CalledProcessError as e2:
            print(f"❌ Failed to install any OpenAI version: {e2}")
            return False

def main():
    """Main function"""
    print("🚀 OpenAI Library Compatibility Fixer")
    print("=" * 50)
    
    # Check current OpenAI installation
    try:
        import openai
        print(f"📋 Current OpenAI version: {openai.__version__}")
        
        # Check if it's a problematic version
        if hasattr(openai, 'ChatCompletion'):
            print("✅ Current version should work with legacy API")
            print("🎉 No changes needed!")
            return True
        else:
            print("⚠️  Current version uses new API format")
            print("🔄 Migration script has been updated to handle this...")
            return True
            
    except ImportError:
        print("❌ OpenAI library not installed")
        
    # Fix the installation
    success = fix_openai_version()
    
    if success:
        print("\n🎉 OpenAI library is now ready!")
        print("🚀 You can now run: python migrate_csv_to_postgres.py")
    else:
        print("\n❌ Could not fix OpenAI installation")
        print("💡 Manual fix options:")
        print("   1. pip install openai==0.28")
        print("   2. pip install --upgrade openai")
        print("   3. Set USE_HYBRID_AI = False in the migration script")

if __name__ == "__main__":
    main()