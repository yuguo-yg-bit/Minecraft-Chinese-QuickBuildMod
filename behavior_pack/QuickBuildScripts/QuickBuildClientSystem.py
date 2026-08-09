# -*- coding: utf-8 -*-
from __future__ import print_function

import mod.client.extraClientApi as clientApi

ClientSystem = clientApi.GetClientSystemCls()


class QuickBuildClientSystem(ClientSystem):

    def __init__(self, namespace, systemName):
        ClientSystem.__init__(self, namespace, systemName)
        print("[QuickBuild] ClientSystem __init__")
        self.mode = None
        self.pointA = None
        self.pointB = None
        self.uiNode = None
        self.uiCreated = False

        namespace = clientApi.GetEngineNamespace()
        systemName = clientApi.GetEngineSystemName()

        self.ListenForEvent("QuickBuild", "QuickBuildServerSystem", "QuickBuildResultEvent", self, self.OnBuildResult)
        self.ListenForEvent("QuickBuild", "QuickBuildServerSystem", "QuickBuildPointRecordedEvent", self, self.OnPointRecorded)
        self.ListenForEvent("QuickBuild", "QuickBuildServerSystem", "QuickBuildUndoDoneEvent", self, self.OnUndoDone)
        self.ListenForEvent(namespace, systemName, "UiInitFinished", self, self.OnUIInitFinished)
        self.ListenForEvent(namespace, systemName, "OnKeyPressInGame", self, self.OnKeyPress)

    def Destroy(self):
        if self.uiNode:
            self.uiNode = None

    def OnUIInitFinished(self, args):
        print("[QuickBuild] OnUIInitFinished fired!")
        self.DoCreateUI()

    def OnKeyPress(self, args):
        isDown = args.get("isDown", "0")
        if isDown != "1":
            return
        key = args.get("key", "")
        if key == "75":
            self.SetMode("clear")
        elif key == "70":
            self.SetMode("fill")
        elif key == "74":
            self.SetMode("extend")
        elif key == "67":
            self.SetMode("copy")
        elif key == "86":
            self.SetMode("paste")
        elif key == "85":
            self.RequestUndo()
        elif key == "8":
            self.ResetMode()

    def DoCreateUI(self):
        if self.uiCreated:
            return
        self.uiCreated = True
        print("[QuickBuild] RegisterUI...")
        clientApi.RegisterUI(
            "QuickBuild",
            "QuickBuildMainUI",
            "QuickBuildScripts.QuickBuildClientSystem.QuickBuildMainScreen",
            "quickbuild.quick_build_main"
        )
        print("[QuickBuild] CreateUI...")
        clientApi.CreateUI("QuickBuild", "QuickBuildMainUI", {"isHud": 1})
        print("[QuickBuild] CreateUI done!")

    def OnBuildResult(self, args):
        print("[QuickBuild] Client OnBuildResult called! args={}".format(args))
        if self.uiNode:
            self.uiNode.SetStatus(args.get("message", ""))

    def OnUndoDone(self, args):
        print("[QuickBuild] Client OnUndoDone called! args={}".format(args))
        if self.uiNode:
            self.uiNode.SetStatus(args.get("message", ""))

    def OnPointRecorded(self, args):
        print("[QuickBuild] Client OnPointRecorded called! args={}".format(args))
        pointIndex = args.get("pointIndex", 0)
        x = args.get("x", 0)
        y = args.get("y", 0)
        z = args.get("z", 0)
        blockName = args.get("blockName", "")
        if pointIndex == 0:
            if blockName == "EMPTY_CLIPBOARD":
                self.mode = None
                if self.uiNode:
                    self.uiNode.SetStatus("")
            return
        if pointIndex == 1:
            self.pointA = (x, y, z)
            if self.mode == "fill" and blockName:
                status = "已选A({},{},{}) 方块:{} 请选B".format(x, y, z, blockName)
            elif self.mode == "extend" and blockName:
                status = "起点({},{},{}) 方块:{} 请选终点".format(x, y, z, blockName)
            elif self.mode == "copy":
                status = "已选A({},{},{}) 请选B(复制)".format(x, y, z)
            elif self.mode == "paste":
                status = "已选A({},{},{}) 请选B(粘贴)".format(x, y, z)
            else:
                status = "已选A({},{},{}) 请选B".format(x, y, z)
            if self.uiNode:
                self.uiNode.SetStatus(status)
        elif pointIndex == 2:
            self.pointB = (x, y, z)
            if self.mode == "extend":
                status = "终点({},{},{}) 正在延长...".format(x, y, z)
            elif self.mode == "copy":
                status = "已选B({},{},{}) 正在复制...".format(x, y, z)
            elif self.mode == "paste":
                status = "已选B({},{},{}) 正在粘贴...".format(x, y, z)
            else:
                status = "已选B({},{},{}) 正在执行...".format(x, y, z)
            if self.uiNode:
                self.uiNode.SetStatus(status)
        elif pointIndex == 3:
            if self.mode == "copy":
                status = "复制完成! {}x{}x{} 共{}个方块".format(x, y, z, blockName)
            elif self.mode == "paste":
                status = "粘贴完成! 共 {} 个方块".format(blockName)
            if self.uiNode:
                self.uiNode.SetStatus(status)

    def SetMode(self, mode):
        print("[QuickBuild] Client SetMode called! mode={}".format(mode))
        self.mode = mode
        self.pointA = None
        self.pointB = None
        playerId = clientApi.GetLocalPlayerId()
        print("[QuickBuild] Client sending SetModeEvent to server, playerId={} mode={}".format(playerId, mode))
        self.NotifyToServer("QuickBuildSetModeEvent", {
            "playerId": playerId,
            "mode": mode
        })
        if mode == "clear":
            status = "请点击/右键方块选点A"
        elif mode == "fill":
            status = "请右键方块选点A(取方块类型)"
        elif mode == "extend":
            status = "请右键方块选起点(取方块类型)"
        elif mode == "copy":
            status = "请点击/右键方块选点A(复制)"
        elif mode == "paste":
            status = "请点击/右键方块选点A(粘贴)"
        else:
            status = ""
        if self.uiNode:
            self.uiNode.SetStatus(status)

    def ResetMode(self):
        self.mode = None
        self.pointA = None
        self.pointB = None
        playerId = clientApi.GetLocalPlayerId()
        self.NotifyToServer("QuickBuildSetModeEvent", {
            "playerId": playerId,
            "mode": ""
        })
        if self.uiNode:
            self.uiNode.SetStatus("")

    def RequestUndo(self):
        print("[QuickBuild] Client RequestUndo")
        playerId = clientApi.GetLocalPlayerId()
        self.NotifyToServer("QuickBuildUndoEvent", {
            "playerId": playerId
        })


class QuickBuildMainScreen(clientApi.GetScreenNodeCls()):

    def __init__(self, namespace, name, param):
        clientApi.GetScreenNodeCls().__init__(self, namespace, name, param)
        print("[QuickBuild] ScreenNode __init__")

    def Create(self):
        print("[QuickBuild] ScreenNode Create!")
        ClearBtn = self.GetBaseUIControl("btn_clear")
        FillBtn = self.GetBaseUIControl("btn_fill")
        ExtendBtn = self.GetBaseUIControl("btn_extend")
        CopyBtn = self.GetBaseUIControl("btn_copy")
        PasteBtn = self.GetBaseUIControl("btn_paste")
        CancelBtn = self.GetBaseUIControl("btn_cancel")
        UndoBtn = self.GetBaseUIControl("btn_undo")

        if ClearBtn:
            button = ClearBtn.asButton()
            if button:
                button.AddTouchEventParams({"isSwallow": True})
                button.SetButtonTouchUpCallback(self.OnClearBtnClick)
        if FillBtn:
            button = FillBtn.asButton()
            if button:
                button.AddTouchEventParams({"isSwallow": True})
                button.SetButtonTouchUpCallback(self.OnFillBtnClick)
        if ExtendBtn:
            button = ExtendBtn.asButton()
            if button:
                button.AddTouchEventParams({"isSwallow": True})
                button.SetButtonTouchUpCallback(self.OnExtendBtnClick)
        if CopyBtn:
            button = CopyBtn.asButton()
            if button:
                button.AddTouchEventParams({"isSwallow": True})
                button.SetButtonTouchUpCallback(self.OnCopyBtnClick)
        if PasteBtn:
            button = PasteBtn.asButton()
            if button:
                button.AddTouchEventParams({"isSwallow": True})
                button.SetButtonTouchUpCallback(self.OnPasteBtnClick)
        if CancelBtn:
            button = CancelBtn.asButton()
            if button:
                button.AddTouchEventParams({"isSwallow": True})
                button.SetButtonTouchUpCallback(self.OnCancelBtnClick)
        if UndoBtn:
            button = UndoBtn.asButton()
            if button:
                button.AddTouchEventParams({"isSwallow": True})
                button.SetButtonTouchUpCallback(self.OnUndoBtnClick)

        self.statusLabel = self.GetBaseUIControl("status_label")
        print("[QuickBuild] statusLabel={}".format(self.statusLabel))

        clientSystem = clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem")
        if clientSystem:
            clientSystem.uiNode = self

    def Destroy(self):
        clientSystem = clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem")
        if clientSystem:
            clientSystem.uiNode = None

    def OnClearBtnClick(self, args):
        clientSystem = clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem")
        if clientSystem:
            clientSystem.SetMode("clear")

    def OnFillBtnClick(self, args):
        clientSystem = clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem")
        if clientSystem:
            clientSystem.SetMode("fill")

    def OnExtendBtnClick(self, args):
        clientSystem = clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem")
        if clientSystem:
            clientSystem.SetMode("extend")

    def OnCopyBtnClick(self, args):
        clientSystem = clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem")
        if clientSystem:
            clientSystem.SetMode("copy")

    def OnPasteBtnClick(self, args):
        clientSystem = clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem")
        if clientSystem:
            clientSystem.SetMode("paste")

    def OnUndoBtnClick(self, args):
        clientSystem = clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem")
        if clientSystem:
            clientSystem.RequestUndo()

    def OnChainBtnClick(self, args):
        clientSystem = clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem")
        if clientSystem:
            clientSystem.OpenChainUI()

    def SetStatus(self, text):
        print("[QuickBuild] SetStatus called! text={}".format(text))
        if hasattr(self, 'statusLabel') and self.statusLabel:
            label = self.statusLabel.asLabel()
            if label:
                label.SetText(text, True)
                print("[QuickBuild] SetStatus SetText done!")
                return
        statusLabel = self.GetBaseUIControl("status_label")
        print("[QuickBuild] SetStatus statusLabel={}".format(statusLabel))
        if statusLabel:
            label = statusLabel.asLabel()
            if label:
                label.SetText(text, True)
                print("[QuickBuild] SetStatus SetText done!")


class QuickBuildChainScreen(clientApi.GetScreenNodeCls()):

    def __init__(self, namespace, name, param):
        clientApi.GetScreenNodeCls().__init__(self, namespace, name, param)
        print("[QuickBuildChain] __init__")
        self.chainWidth = 3
        self.chainHeight = 3
        self.chainDepth = 2
        self.anchorX = 0
        self.anchorY = 0
        self.lockX = False
        self.lockY = False
        self.isActive = False
        self.isPaused = False
        self.focus = "w"

    def OnKeyPress(self, key):
        if key == "9":
            if self.focus == "w":
                self.focus = "h"
            elif self.focus == "h":
                self.focus = "d"
            else:
                self.focus = "w"
            self._updateFocusIndicator()
            return True
        if key == "49":
            self._setFocusDim(1)
            return True
        if key == "50":
            self._setFocusDim(2)
            return True
        if key == "51":
            self._setFocusDim(3)
            return True
        if key == "52":
            self._setFocusDim(4)
            return True
        if key == "53":
            self._setFocusDim(5)
            return True
        if key == "37":
            if self.anchorX > 0:
                self.anchorX -= 1
                self._updateGrid()
            return True
        if key == "39":
            if self.anchorX < self.chainWidth - 1:
                self.anchorX += 1
                self._updateGrid()
            return True
        if key == "38":
            if self.anchorY > 0:
                self.anchorY -= 1
                self._updateGrid()
            return True
        if key == "40":
            if self.anchorY < self.chainHeight - 1:
                self.anchorY += 1
                self._updateGrid()
            return True
        if key == "13":
            self.OnStart(None)
            return True
        if key == "32":
            if self.isActive:
                self.OnPause(None)
            return True
        if key == "8":
            self.OnCancel(None)
            return True
        if key == "88":
            self.OnLockX(None)
            return True
        if key == "89":
            self.OnLockY(None)
            return True
        if key == "187" or key == "107":
            self._adjustFocusDim(1)
            return True
        if key == "189" or key == "109":
            self._adjustFocusDim(-1)
            return True
        return False

    def _setFocusDim(self, val):
        if self.focus == "w":
            self.chainWidth = val
            if self.anchorX >= val:
                self.anchorX = val - 1
        elif self.focus == "h":
            self.chainHeight = val
            if self.anchorY >= val:
                self.anchorY = val - 1
        else:
            self.chainDepth = val
        self._updateAll()

    def _adjustFocusDim(self, delta):
        if self.focus == "w":
            val = self.chainWidth + delta
            if val < 1:
                val = 1
            if val > 5:
                val = 5
            self.chainWidth = val
            if self.anchorX >= val:
                self.anchorX = val - 1
        elif self.focus == "h":
            val = self.chainHeight + delta
            if val < 1:
                val = 1
            if val > 5:
                val = 5
            self.chainHeight = val
            if self.anchorY >= val:
                self.anchorY = val - 1
        else:
            val = self.chainDepth + delta
            if val < 1:
                val = 1
            if val > 10:
                val = 10
            self.chainDepth = val
        self._updateAll()

    def _updateFocusIndicator(self):
        if self.focus == "w":
            self._setLabel("focus_indicator", "[W]")
        elif self.focus == "h":
            self._setLabel("focus_indicator", "[H]")
        else:
            self._setLabel("focus_indicator", "[D]")

    def Create(self):
        print("[QuickBuildChain] Create!")
        clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem").chainScreen = self
        self._bindBtn("btn_close", self.OnClose)
        self._bindBtn("btn_w_minus", self.OnWMinus)
        self._bindBtn("btn_w_plus", self.OnWPlus)
        self._bindBtn("btn_h_minus", self.OnHMinus)
        self._bindBtn("btn_h_plus", self.OnHPlus)
        self._bindBtn("btn_d_minus", self.OnDMinus)
        self._bindBtn("btn_d_plus", self.OnDPlus)
        self._bindBtn("btn_lock_x", self.OnLockX)
        self._bindBtn("btn_lock_y", self.OnLockY)
        self._bindBtn("btn_start", self.OnStart)
        self._bindBtn("btn_pause", self.OnPause)
        self._bindBtn("btn_cancel", self.OnCancel)

        for r in range(5):
            for c in range(5):
                name = "anc_r{}_c{}".format(r, c)
                self._bindBtn(name, lambda args, row=r, col=c: self.OnAnchorClick(row, col))

        self._updateAll()

    def _bindBtn(self, name, callback):
        btn = self.GetBaseUIControl(name)
        if btn:
            button = btn.asButton()
            if button:
                button.AddTouchEventParams({"isSwallow": True})
                button.SetButtonTouchUpCallback(callback)

    def _setLabel(self, name, text):
        ctrl = self.GetBaseUIControl(name)
        if ctrl:
            label = ctrl.asLabel()
            if label:
                label.SetText(text, True)

    def _setVisible(self, name, visible):
        ctrl = self.GetBaseUIControl(name)
        if ctrl:
            ctrl.SetVisible(visible)

    def _updateAll(self):
        self._setLabel("w_value", str(self.chainWidth))
        self._setLabel("h_value", str(self.chainHeight))
        self._setLabel("d_value", str(self.chainDepth))
        self._updateGrid()
        self._updateLockButtons()
        self._updateActionButtons()

    def _updateGrid(self):
        for r in range(5):
            for c in range(5):
                name = "anc_r{}_c{}".format(r, c)
                visible = (r < self.chainHeight and c < self.chainWidth)
                self._setVisible(name, visible)
                if visible and r == self.anchorY and c == self.anchorX:
                    ctrl = self.GetBaseUIControl(name)
                    if ctrl:
                        button = ctrl.asButton()
                        if button:
                            img = button.GetChildByName("{}_d".format(name))
                            if img:
                                img.SetAlpha(1.0)
                elif visible:
                    ctrl = self.GetBaseUIControl(name)
                    if ctrl:
                        button = ctrl.asButton()
                        if button:
                            img = button.GetChildByName("{}_d".format(name))
                            if img:
                                img.SetAlpha(0.5)

    def _updateLockButtons(self):
        self._setLabel("btn_lock_x_label", "开(X)" if self.lockX else "关(X)")
        self._setLabel("btn_lock_y_label", "开(Y)" if self.lockY else "关(Y)")

    def _updateActionButtons(self):
        if self.isActive:
            self._setLabel("btn_start_label", "停止(回车)")
            self._setVisible("btn_pause", True)
            self._setLabel("btn_pause_label", "继续(空格)" if self.isPaused else "暂停(空格)")
        else:
            self._setLabel("btn_start_label", "开启(回车)")
            self._setVisible("btn_pause", False)
            self._setLabel("btn_pause_label", "暂停(空格)")

    def OnClose(self, args):
        print("[QuickBuildChain] Close!")
        self._doClose()

    def _doClose(self):
        self.isActive = False
        self.isPaused = False
        clientSystem = clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem")
        if clientSystem:
            clientSystem.chainScreen = None
        self.SetVisible(False)
        clientApi.PopScreen("QuickBuild", "QuickBuildChainUI")

    def OnWMinus(self, args):
        if self.chainWidth > 1:
            self.chainWidth -= 1
            if self.anchorX >= self.chainWidth:
                self.anchorX = self.chainWidth - 1
            self._updateAll()

    def OnWPlus(self, args):
        if self.chainWidth < 5:
            self.chainWidth += 1
            self._updateAll()

    def OnHMinus(self, args):
        if self.chainHeight > 1:
            self.chainHeight -= 1
            if self.anchorY >= self.chainHeight:
                self.anchorY = self.chainHeight - 1
            self._updateAll()

    def OnHPlus(self, args):
        if self.chainHeight < 5:
            self.chainHeight += 1
            self._updateAll()

    def OnDMinus(self, args):
        if self.chainDepth > 1:
            self.chainDepth -= 1
            self._updateAll()

    def OnDPlus(self, args):
        if self.chainDepth < 10:
            self.chainDepth += 1
            self._updateAll()

    def OnAnchorClick(self, row, col):
        print("[QuickBuildChain] Anchor clicked! row={} col={}".format(row, col))
        if row < self.chainHeight and col < self.chainWidth:
            self.anchorX = col
            self.anchorY = row
            self._updateGrid()

    def OnLockX(self, args):
        self.lockX = not self.lockX
        self._updateLockButtons()
        if self.isActive:
            self._syncConfig()

    def OnLockY(self, args):
        self.lockY = not self.lockY
        self._updateLockButtons()
        if self.isActive:
            self._syncConfig()

    def OnStart(self, args):
        print("[QuickBuildChain] Start/Stop!")
        playerId = clientApi.GetLocalPlayerId()
        if self.isActive:
            self.isActive = False
            self.isPaused = False
            clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem").NotifyToServer("QuickBuildChainStopEvent", {
                "playerId": playerId
            })
            self._setLabel("chain_status", "已停止")
        else:
            self.isActive = True
            self.isPaused = False
            self._syncConfig()
            self._setLabel("chain_status", "开采中...")
        self._updateActionButtons()

    def OnPause(self, args):
        print("[QuickBuildChain] Pause/Resume!")
        playerId = clientApi.GetLocalPlayerId()
        if self.isPaused:
            self.isPaused = False
            self._syncConfig()
            self._setLabel("chain_status", "开采中...")
        else:
            self.isPaused = True
            clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem").NotifyToServer("QuickBuildChainPauseEvent", {
                "playerId": playerId,
                "paused": True
            })
            self._setLabel("chain_status", "已暂停")
        self._updateActionButtons()

    def OnCancel(self, args):
        print("[QuickBuildChain] Cancel!")
        self._doClose()

    def Destroy(self):
        print("[QuickBuildChain] Destroy!")
        clientSystem = clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem")
        if clientSystem:
            clientSystem.chainScreen = None
        if self.isActive:
            self.isActive = False
            self.isPaused = False
            playerId = clientApi.GetLocalPlayerId()
            clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem").NotifyToServer("QuickBuildChainStopEvent", {
                "playerId": playerId
            })

    def _syncConfig(self):
        playerId = clientApi.GetLocalPlayerId()
        clientApi.GetSystem("QuickBuild", "QuickBuildClientSystem").NotifyToServer("QuickBuildChainConfigEvent", {
            "playerId": playerId,
            "width": self.chainWidth,
            "height": self.chainHeight,
            "depth": self.chainDepth,
            "anchorX": self.anchorX,
            "anchorY": self.anchorY,
            "lockX": self.lockX,
            "lockY": self.lockY
        })