# -*- coding: utf-8 -*-
from __future__ import print_function

from mod.common.mod import Mod
import mod.server.extraServerApi as serverApi
import mod.client.extraClientApi as clientApi


@Mod.Binding(name="QuickBuildScripts", version="1.0.0")
class QuickBuild(object):

    def __init__(self):
        pass

    @Mod.InitServer()
    def initServer(self):
        serverApi.RegisterSystem(
            "QuickBuild",
            "QuickBuildServerSystem",
            "QuickBuildScripts.QuickBuildServerSystem.QuickBuildServerSystem"
        )

    @Mod.DestroyServer()
    def destroyServer(self):
        pass

    @Mod.InitClient()
    def initClient(self):
        clientApi.RegisterSystem(
            "QuickBuild",
            "QuickBuildClientSystem",
            "QuickBuildScripts.QuickBuildClientSystem.QuickBuildClientSystem"
        )

    @Mod.DestroyClient()
    def destroyClient(self):
        pass