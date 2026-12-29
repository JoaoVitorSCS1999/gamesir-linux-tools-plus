"""8BitDo backend for Deadband.

First device: the 8BitDo Ultimate 2 Wireless (2dc8:6012), including through its
2.4G receiver, which enumerates with the generic X-input id 2dc8:310b.

Unlike the GameSir pads (a register map) the Ultimate 2 keeps ONE 1592-byte
settings image holding three profiles, read and written in 45-byte pieces.

Modules:
  protocol   - hidraw discovery, packet framing, image read/write/commit
  ultimate2  - the settings image codec: bytes <-> named settings (pure, no I/O)
  art        - pictures read from the user's own copy of 8BitDo's program

The format was worked out from the behaviour of 8BitDo's own configuration
software and checked against a real controller.
"""
