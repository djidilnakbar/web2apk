import shutil

if shutil.which("pkg"):
    from .server import main
    main()
else:  # panel hosting: yang dijalankan bot Telegram
    from .telegram import run
    run()
