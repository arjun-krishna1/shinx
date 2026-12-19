Installation
============

.. _installation:

Use Python 3.11 or later in a virtual environment. To install SHINX from
the main branch, make sure Git is available and run

.. code-block:: console

   $ python -m pip install "git+https://github.com/arjun-krishna1/shinx.git@main"

If you already have a checkout, install from its root instead

.. code-block:: console

   $ python -m pip install -e .

Check the installation and list the available probes

.. code-block:: console

   $ shinx --version
   $ python -m shinx --list_probes

See :doc:`usage` for scanner commands or try the :doc:`experiments` example
with a scripted target.
