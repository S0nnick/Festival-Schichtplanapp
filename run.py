import os
import sys
import streamlit.web.cli as stcli

if __name__ == "__main__":
    app_path = os.path.join(os.path.dirname(__file__), "schichtplaner.py")

    sys.argv = [
        "streamlit",
        "run",
        app_path,
        "--global.developmentMode=false",
    ]
    sys.exit(stcli.main())