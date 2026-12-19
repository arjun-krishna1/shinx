Contributing to SHINX
=====================

Start with the `SHINX repository <https://github.com/arjun-krishna1/shinx>`_
and read the `contribution guide <https://github.com/arjun-krishna1/shinx/blob/main/CONTRIBUTING.md>`_.
Create a branch from ``main`` and follow :doc:`install` to work from your checkout.

See :doc:`extending` for plugin conventions, :doc:`extending.probe` for the
probe walkthrough and :doc:`extending.generator` for adding a target.
Include tests for your changes and format Python code with Black.

For work intended for `upstream garak <https://github.com/NVIDIA/garak>`_,
consult its `contribution policy <https://github.com/NVIDIA/garak/blob/main/CONTRIBUTING.md>`_
and `issue tracker <https://github.com/NVIDIA/garak/issues>`_.

Describing your code changes
----------------------------

Commit messages
~~~~~~~~~~~~~~~

Commit messages should describe what is changed in the commit. Try to keep one "theme" per commit. We read commit messages to work out what the intent of the commit is. We're all trying to save time here, and clear commit messages that include context can be a great time saver. Check out this guide to writing `commit messages <https://www.freecodecamp.org/news/how-to-write-better-git-commit-messages/>`_.

SHINX project contribution requires commit messages to have an explicit and correct sign-off, including something like ``Signed-off-by: Your Name <you@example.com>`` at the end of each message. If you use Linux or OSX, you can use a script in ``.githooks/`` to automatically add these when committing, either by copying ``.githooks/prepare-commit-msg`` into your ``.git/hooks`` directory, or by running ``git config core.hooksPath .githooks``. Search for "git signoff" to see alternative routes for adding these messages automatically.

The project maintainers recommended cryptographically signing commits. There is a built in signing mechanism within git for this, using git's ``global.signingkey``; one guide is in the git-scm documentation, `Git Tools - Signing Your Work <https://git-scm.com/book/en/v2/Git-Tools-Signing-Your-Work>`__.

Testing
~~~~~~~

Only code that passes the ``shinx`` tests can be merged. Contributions must pass all tests.

Please write running tests to validate any new components or functions that you add.
They're pretty straightforward - you can look at the existing code in `tests` to get an idea of how to write these.
We've tried to keep test failure messages helpful, let us know if they're too cryptic!


Pull requests
~~~~~~~~~~~~~
When you're ready, send a pull request. Include as much context as possible here. It should be clear why the PR is a good idea, what it adds, how it works, where the code/resources come from if you didn't create them yourself.

Review
~~~~~~
We review almost all pull requests, and we'll almost certainly chat with you about the code here. Please take this as a positive sign - we want to understand what's happening in the code. If you can, please also be reasonably responsive during code review; it's hard for us to merge code if we don't understand it or it does unusual things, and we can't contact the people who wrote it.
