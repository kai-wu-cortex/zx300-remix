/* SPDX-License-Identifier: MIT
 * panic=abort. No unwind may cross the C boundary. */
#include <stdlib.h>
__attribute__((noreturn,visibility("hidden"))) void rust_eh_personality(void){abort();}
