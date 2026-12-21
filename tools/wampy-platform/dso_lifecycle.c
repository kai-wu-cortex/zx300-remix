/* Shared-object C++ termination glue for the pinned Zig/Linux link.
 *
 * The link does not supply GCC crtbeginS. C++ initialization uses
 * __cxa_atexit, so dlclose must finalize registrations for this DSO while its
 * code is still mapped. This is normal ELF/Itanium lifecycle glue, not a
 * loader workaround. No QPA instance, thread or audio interface is created.
 */
__attribute__((visibility("hidden"))) void *__dso_handle = &__dso_handle;
extern void __cxa_finalize(void *dso);

__attribute__((destructor)) static void finalize_this_dso(void)
{
    __cxa_finalize(__dso_handle);
}
