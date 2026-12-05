import sys

if __name__ == '__main__':
    if sys.argv[1:] == ['--pin-worker']:
        from screenpin.pin import run
        run()
    else:
        from screenpin.app import main
        raise SystemExit(main())
