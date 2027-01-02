// Finder entry point for the persistent launcher. Keep one signed game,
// one Python runtime and one copy of the game data for both entry points.
#import <AppKit/AppKit.h>
#include <stdlib.h>
#include <unistd.h>

int main(int argc, char **argv) {
    @autoreleasepool {
        NSURL *folder = NSBundle.mainBundle.bundleURL.URLByDeletingLastPathComponent;
        NSURL *url = [folder URLByAppendingPathComponent:@"PoP2Mac.app" isDirectory:YES];
        NSBundle *game = [NSBundle bundleWithURL:url];
        NSString *program = game.executablePath;
        if ([game.bundleIdentifier isEqualToString:@"io.github.pessegos.pop2mac"] && program) {
            // Replace this process before creating any windows. The game
            // and its import workers must see the real PyInstaller executable.
            char **args = calloc((size_t)argc + 2, sizeof(char *));
            if (args) {
                args[0] = (char *)program.fileSystemRepresentation;
                args[1] = "--launcher";
                for (int i = 1; i < argc; ++i) {
                    args[i + 1] = argv[i];
                }
                execv(args[0], args);
                free(args);
            }
        }

        [NSApplication sharedApplication];
        NSAlert *alert = [[NSAlert alloc] init];
        alert.messageText = @"Couldn’t open PoP2Mac.app";
        alert.informativeText = @"Move PoP2Mac.app and PoP2 Launcher.app together into Applications. "
                                 @"Open PoP2Mac.app once, then try the launcher again.";
        [alert runModal];
        return EXIT_FAILURE;
    }
}
