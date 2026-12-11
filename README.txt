Hubert - the VS Code and Claude hub. Shows every Claude Code chat open on this PC:
in VS Code, in the Claude app or in a terminal.

Install:    double-click "Install Hubert.cmd". Nothing else is needed - if this PC
            has no Python, the installer adds it automatically (about a minute).
Remove:     double-click "Uninstall Hubert.cmd"

After installing, reload VS Code so open chats pick up the hooks.

Using it
  Click a chat          see what it is doing, read or hear its last message, reply
  Reply box             type @ to pick a chat to tag; Ctrl+Z / Ctrl+Y undo and redo
  Read aloud            Pause / Resume carry on where it left off; click a sentence
                        in the message to read from there
  Arrow icon            jump to that chat in VS Code
  X on a chat           end that session (asks first)
  Gear icon             sound, light/dark, read-aloud voice, floating window or
                        taskbar-corner only, start with Windows, quit
  Taskbar-corner icon   click to open the hub; right-click for options
  Pop-up alert          in taskbar-corner mode a small pop-up appears for a few seconds
                        when a chat needs you or finishes; click it to open that chat
  Drag the header       put it anywhere; near the bottom of the screen it opens upward

Messaging between chats
  Each chat has a handle shown on its card, like @fix-the-invoice. In one chat, tag
  another with its handle or full name ("@fix-the-invoice why does the test fail?").
  Press Esc if Claude Code's file list pops up. The chat sends the message through
  Hubert and gets the other chat's reply back. The first message between two chats
  shows Allow / Deny in Hubert. A busy chat gets the message when it finishes its
  current step; an idle chat in VS Code or the Claude app gets it pasted in; an
  idle chat in a terminal shows "needs you" with Copy & open - paste it into that chat and the reply still
  goes back. Chains stop at 3 chats and 10 messages per prompt you type.
  Reload chats that were open before installing, so they can receive messages.
