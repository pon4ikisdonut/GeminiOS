#!/usr/bin/env python3
"""Open a clipboard draft for review without putting its contents in argv."""
import os

if __name__ == "__main__":
    os.execl("/usr/bin/gemini-overlay", "gemini-overlay", "--clipboard")
