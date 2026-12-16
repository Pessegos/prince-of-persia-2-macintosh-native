"""Linux/macOS game entry; the same executable also runs the asset import."""

if __name__ == '__main__':
    # Must run before parsing app arguments or importing gameplay. Spawned
    # ProcessPoolExecutor workers take PyInstaller's multiprocessing route.
    import multiprocessing
    import sys
    multiprocessing.freeze_support()

    # The CD importer starts scenery and music pools from different threads.
    # Forking the running importer can leave a child waiting on an inherited
    # lock at shutdown. Start fresh workers as on macOS and Windows.
    if sys.platform == 'linux' and sys.argv[1:2] in (['--import-assets'], ['--prepare-dos-music'], ['--smoke-pool']):
        multiprocessing.set_start_method('spawn')

    from pop2.packaged_app import main
    main()
