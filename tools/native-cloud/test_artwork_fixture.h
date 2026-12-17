/* SPDX-License-Identifier: MIT. Use sizeof(literal)-1, including embedded NULs. */
/* One grayscale 1x1 JPEG block, luminance 128. */
#define TEST_COVER_JPEG \
    "\xff\xd8\xff\xdb\0\x43\0" \
    "\1\1\1\1\1\1\1\1\1\1\1\1\1\1\1\1" \
    "\1\1\1\1\1\1\1\1\1\1\1\1\1\1\1\1" \
    "\1\1\1\1\1\1\1\1\1\1\1\1\1\1\1\1" \
    "\1\1\1\1\1\1\1\1\1\1\1\1\1\1\1\1" \
    "\xff\xc0\0\x0b\x08\0\1\0\1\1\1\x11\0" \
    "\xff\xc4\0\x26" \
    "\0\1\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0" \
    "\x10\1\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0" \
    "\xff\xda\0\x08\1\1\0\0\x3f\0\x3f\xff\xd9"
/* tests/artwork-fixture.png */
#define TEST_COVER_PNG \
    "\211PNG\r\n\032\n\0\0\0\rIHDR\0\0\0\2\0\0\0\2\x08\2\0\0\0\xfd\xd4\x9a\x73" \
    "\0\0\0\x10IDAT\x78\x9c\x63\x78\xd0\xe0\0\x44\x0c\x10\x0a\0\x30\x0e\6\x81\xa6\x52\x6a\3" \
    "\0\0\0\0IEND\xae\x42\x60\x82"
