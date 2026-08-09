# -*- coding: utf-8 -*-
from __future__ import print_function

import mod.server.extraServerApi as serverApi

ServerSystem = serverApi.GetServerSystemCls()

BATCH_SIZE = 10000


class QuickBuildServerSystem(ServerSystem):

    def __init__(self, namespace, systemName):
        ServerSystem.__init__(self, namespace, systemName)
        print("[QuickBuild] ServerSystem __init__")
        self.playerModes = {}
        self.playerPoints = {}
        self.playerLastOp = {}
        self.playerClipboard = {}
        self.playerChainConfig = {}
        self.playerChainState = {}
        self.playerChainHistory = {}
        self.chainTimer = None
        self.batchTasks = {}
        self.batchTimer = None

        namespace = serverApi.GetEngineNamespace()
        systemName = serverApi.GetEngineSystemName()

        self.ListenForEvent("QuickBuild", "QuickBuildClientSystem", "QuickBuildSetModeEvent", self, self.OnSetMode)
        self.ListenForEvent("QuickBuild", "QuickBuildClientSystem", "QuickBuildUndoEvent", self, self.OnUndo)
        self.ListenForEvent("QuickBuild", "QuickBuildClientSystem", "QuickBuildChainConfigEvent", self, self.OnChainConfig)
        self.ListenForEvent("QuickBuild", "QuickBuildClientSystem", "QuickBuildChainStopEvent", self, self.OnChainStop)
        self.ListenForEvent("QuickBuild", "QuickBuildClientSystem", "QuickBuildChainPauseEvent", self, self.OnChainPause)
        self.ListenForEvent(namespace, systemName, "ServerPlayerTryDestroyBlockEvent", self, self.OnBlockDestroy)
        self.ListenForEvent(namespace, systemName, "ServerItemUseOnEvent", self, self.OnBlockUse)

        self._ensureChainTimer()

    def _sendMsg(self, playerId, msg):
        levelId = serverApi.GetLevelId()
        gameComp = serverApi.GetEngineCompFactory().CreateGame(levelId)
        gameComp.SetNotifyMsg(msg, playerId)

    def _getBlockComp(self):
        levelId = serverApi.GetLevelId()
        return serverApi.GetEngineCompFactory().CreateBlockInfo(levelId)

    def _saveBlocks(self, blockComp, dimId, minX, maxX, minY, maxY, minZ, maxZ):
        saved = []
        for x in range(minX, maxX + 1):
            for y in range(minY, maxY + 1):
                for z in range(minZ, maxZ + 1):
                    blockDict = blockComp.GetBlockNew((x, y, z), dimId)
                    name = blockDict.get("name", "minecraft:air") if blockDict else "minecraft:air"
                    saved.append((x, y, z, name))
        return saved

    def _restoreBlocks(self, blockComp, dimId, saved):
        count = 0
        for x, y, z, name in saved:
            blockComp.SetBlockNew((x, y, z), {"name": name}, dimensionId=dimId)
            count += 1
        return count

    def _lineBlocks(self, x1, y1, z1, x2, y2, z2):
        blocks = []
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        dz = abs(z2 - z1)
        sx = 1 if x1 < x2 else -1
        sy = 1 if y1 < y2 else -1
        sz = 1 if z1 < z2 else -1
        x, y, z = x1, y1, z1

        if dx >= dy and dx >= dz:
            err1 = 2 * dy - dx
            err2 = 2 * dz - dx
            for _ in range(dx + 1):
                blocks.append((x, y, z))
                if err1 > 0:
                    y += sy
                    err1 -= 2 * dx
                if err2 > 0:
                    z += sz
                    err2 -= 2 * dx
                err1 += 2 * dy
                err2 += 2 * dz
                x += sx
        elif dy >= dx and dy >= dz:
            err1 = 2 * dx - dy
            err2 = 2 * dz - dy
            for _ in range(dy + 1):
                blocks.append((x, y, z))
                if err1 > 0:
                    x += sx
                    err1 -= 2 * dy
                if err2 > 0:
                    z += sz
                    err2 -= 2 * dy
                err1 += 2 * dx
                err2 += 2 * dz
                y += sy
        else:
            err1 = 2 * dx - dz
            err2 = 2 * dy - dz
            for _ in range(dz + 1):
                blocks.append((x, y, z))
                if err1 > 0:
                    x += sx
                    err1 -= 2 * dz
                if err2 > 0:
                    y += sy
                    err2 -= 2 * dz
                err1 += 2 * dx
                err2 += 2 * dy
                z += sz
        return blocks

    def OnSetMode(self, args):
        print("[QuickBuild] Server OnSetMode called! args={}".format(args))
        playerId = args.get("playerId", "")
        mode = args.get("mode", "")
        if mode:
            self.playerModes[playerId] = mode
            self.playerPoints[playerId] = []
            if mode == "clear":
                self._sendMsg(playerId, "两点清除: 请点击/右键方块选点A")
            elif mode == "fill":
                self._sendMsg(playerId, "两点填充: 请右键方块选点A(取方块类型)")
            elif mode == "extend":
                self._sendMsg(playerId, "单点延长: 请右键方块选起点(取方块类型)")
            elif mode == "copy":
                self._sendMsg(playerId, "复制: 请点击/右键方块选点A")
            elif mode == "paste":
                if playerId not in self.playerClipboard or not self.playerClipboard[playerId]:
                    self._sendMsg(playerId, "请先复制一个区域!")
                    del self.playerModes[playerId]
                    self.NotifyToClient(playerId, "QuickBuildPointRecordedEvent", {
                        "pointIndex": 0, "x": 0, "y": 0, "z": 0, "blockName": "EMPTY_CLIPBOARD"
                    })
                    return
                self._sendMsg(playerId, "粘贴: 请点击/右键方块选点A")
            print("[QuickBuild] Server set mode={} for player={}".format(mode, playerId))
        else:
            if playerId in self.playerModes:
                del self.playerModes[playerId]
            if playerId in self.playerPoints:
                del self.playerPoints[playerId]
            print("[QuickBuild] Server reset mode for player={}".format(playerId))

    def _recordPoint(self, playerId, mode, x, y, z, dimensionId, blockName):
        if playerId not in self.playerPoints:
            self.playerPoints[playerId] = []

        points = self.playerPoints[playerId]
        if points and points[-1][:3] == (x, y, z):
            self._sendMsg(playerId, "不能重复选择同一个方块!")
            return

        if len(points) == 0 and mode == "fill":
            points.append((x, y, z, dimensionId, blockName))
            self._sendMsg(playerId, "已选点A({},{},{}) 方块:{} 请选点B".format(x, y, z, blockName))
            self.NotifyToClient(playerId, "QuickBuildPointRecordedEvent", {
                "pointIndex": 1, "x": x, "y": y, "z": z, "blockName": blockName
            })
        elif len(points) == 0 and mode == "extend":
            points.append((x, y, z, dimensionId, blockName))
            self._sendMsg(playerId, "起点({},{},{}) 方块:{} 请选终点".format(x, y, z, blockName))
            self.NotifyToClient(playerId, "QuickBuildPointRecordedEvent", {
                "pointIndex": 1, "x": x, "y": y, "z": z, "blockName": blockName
            })
        elif len(points) == 0:
            points.append((x, y, z, dimensionId, ""))
            self._sendMsg(playerId, "已选点A({},{},{}) 请选点B".format(x, y, z))
            self.NotifyToClient(playerId, "QuickBuildPointRecordedEvent", {
                "pointIndex": 1, "x": x, "y": y, "z": z
            })
        elif len(points) == 1:
            points.append((x, y, z, dimensionId, ""))
            if mode == "extend":
                self._sendMsg(playerId, "终点({},{},{}) 正在延长...".format(x, y, z))
            else:
                self._sendMsg(playerId, "已选点B({},{},{}) 正在执行...".format(x, y, z))
            self.NotifyToClient(playerId, "QuickBuildPointRecordedEvent", {
                "pointIndex": 2, "x": x, "y": y, "z": z
            })
            self.ExecuteBuild(playerId, mode, points[0], points[1])
            del self.playerModes[playerId]
            del self.playerPoints[playerId]

    def OnBlockDestroy(self, args):
        playerId = args.get("playerId", "")
        if playerId not in self.playerModes:
            return

        args["cancel"] = True
        mode = self.playerModes[playerId]
        x = args.get("x", 0)
        y = args.get("y", 0)
        z = args.get("z", 0)
        dimensionId = args.get("dimensionId", 0)
        blockName = args.get("fullName", args.get("blockName", ""))
        print("[QuickBuild] Server OnBlockDestroy - point({},{},{}) dim={} mode={} block={}".format(x, y, z, dimensionId, mode, blockName))
        self._recordPoint(playerId, mode, x, y, z, dimensionId, blockName)

    def OnBlockUse(self, args):
        playerId = args.get("entityId", "")
        if playerId not in self.playerModes:
            return

        args["cancel"] = True
        mode = self.playerModes[playerId]
        x = args.get("x", 0)
        y = args.get("y", 0)
        z = args.get("z", 0)
        dimensionId = args.get("dimensionId", 0)
        if mode == "fill" or mode == "extend":
            blockName = args.get("itemName", "") or args.get("blockName", "")
        else:
            blockName = args.get("blockName", "")
        print("[QuickBuild] Server OnBlockUse - point({},{},{}) dim={} mode={} block={}".format(x, y, z, dimensionId, mode, blockName))
        self._recordPoint(playerId, mode, x, y, z, dimensionId, blockName)

    def ExecuteBuild(self, playerId, mode, pointA, pointB):
        x1, y1, z1 = pointA[0], pointA[1], pointA[2]
        x2, y2, z2 = pointB[0], pointB[1], pointB[2]
        dimId = pointA[3]

        if mode == "extend":
            self.ExecuteExtend(playerId, pointA, pointB)
            return
        if mode == "copy":
            self.ExecuteCopy(playerId, pointA, pointB)
            return
        if mode == "paste":
            self.ExecutePaste(playerId, pointA, pointB)
            return

        minX = min(x1, x2)
        maxX = max(x1, x2)
        minY = min(y1, y2)
        maxY = max(y1, y2)
        minZ = min(z1, z2)
        maxZ = max(z1, z2)

        blockCount = (maxX - minX + 1) * (maxY - minY + 1) * (maxZ - minZ + 1)
        print("[QuickBuild] ExecuteBuild area({},{},{}) to ({},{},{}) dim={} count={}".format(minX, minY, minZ, maxX, maxY, maxZ, dimId, blockCount))

        blockComp = self._getBlockComp()

        saved = self._saveBlocks(blockComp, dimId, minX, maxX, minY, maxY, minZ, maxZ)

        blockList = []
        for x in range(minX, maxX + 1):
            for y in range(minY, maxY + 1):
                for z in range(minZ, maxZ + 1):
                    blockList.append((x, y, z))

        fillBlockName = ""
        if mode == "fill":
            fillBlockName = pointA[4] if len(pointA) > 4 and pointA[4] else "minecraft:stone"

        self._startBatchTask(playerId, mode, blockList, dimId, blockComp, saved, fillBlockName)

    def _startBatchTask(self, playerId, taskType, blockList, dimId, blockComp, saved, fillBlockName=""):
        self.batchTasks[playerId] = {
            "type": taskType,
            "blocks": blockList,
            "dimId": dimId,
            "comp": blockComp,
            "saved": saved,
            "fillBlockName": fillBlockName,
            "index": 0,
            "total": len(blockList),
            "batchNum": 0
        }
        self._ensureBatchTimer()
        self._sendMsg(playerId, "开始{}({}方块，分{}批)...".format(
            {"clear":"清理","fill":"填充","extend":"延长","copy":"复制","paste":"粘贴"}.get(taskType,taskType),
            len(blockList),
            (len(blockList) + BATCH_SIZE - 1) // BATCH_SIZE
        ))

    def _ensureBatchTimer(self):
        if self.batchTimer is not None:
            return
        try:
            levelId = serverApi.GetLevelId()
            gameComp = serverApi.GetEngineCompFactory().CreateGame(levelId)
            self.batchTimer = gameComp.AddRepeatedTimer(0.05, self._processBatchTick)
            print("[QuickBuild] Batch timer started!")
        except Exception as e:
            print("[QuickBuild] Failed to start batch timer: {}".format(e))

    def _processBatchTick(self):
        try:
            for playerId in list(self.batchTasks.keys()):
                task = self.batchTasks.get(playerId)
                if not task:
                    continue
                self._processOneBatch(playerId, task)
        except Exception as e:
            print("[QuickBuild] _processBatchTick error: {}".format(e))

    def _processOneBatch(self, playerId, task):
        taskType = task["type"]
        blocks = task["blocks"]
        dimId = task["dimId"]
        blockComp = task["comp"]
        saved = task["saved"]
        fillBlockName = task["fillBlockName"]
        idx = task["index"]
        total = task["total"]

        end = min(idx + BATCH_SIZE, total)
        for i in range(idx, end):
            block = blocks[i]
            x, y, z = block[0], block[1], block[2]
            if taskType == "clear":
                blockComp.SetBlockNew((x, y, z), {"name": "minecraft:air"}, dimensionId=dimId)
            elif taskType == "fill" or taskType == "extend":
                blockComp.SetBlockNew((x, y, z), {"name": fillBlockName}, dimensionId=dimId)
            elif taskType == "paste":
                name = block[3] if len(block) > 3 else "minecraft:air"
                blockComp.SetBlockNew((x, y, z), {"name": name}, dimensionId=dimId)

        task["index"] = end
        task["batchNum"] += 1
        bn = task["batchNum"]
        totalBatches = (total + BATCH_SIZE - 1) // BATCH_SIZE

        if end >= total:
            self.playerLastOp[playerId] = {
                "type": taskType,
                "saved": saved,
                "dimId": dimId
            }
            del self.batchTasks[playerId]
            self._sendMsg(playerId, "第{}/{}批 完成! 共{}个方块".format(bn, totalBatches, total))
            self.NotifyToClient(playerId, "QuickBuildUndoDoneEvent", {
                "message": "执行完成! 共{}个方块".format(total)
            })
        else:
            self._sendMsg(playerId, "第{}/{}批 完成({}方块)".format(bn, totalBatches, BATCH_SIZE))

    def ExecuteExtend(self, playerId, pointA, pointB):
        x1, y1, z1 = pointA[0], pointA[1], pointA[2]
        x2, y2, z2 = pointB[0], pointB[1], pointB[2]
        dimId = pointA[3]
        fillBlockName = pointA[4] if len(pointA) > 4 and pointA[4] else "minecraft:stone"

        line = self._lineBlocks(x1, y1, z1, x2, y2, z2)
        blockCount = len(line)
        print("[QuickBuild] ExecuteExtend from({},{},{}) to({},{},{}) dim={} count={}".format(x1, y1, z1, x2, y2, z2, dimId, blockCount))

        blockComp = self._getBlockComp()
        saved = self._saveBlocksLine(blockComp, dimId, line)

        self._startBatchTask(playerId, "extend", line, dimId, blockComp, saved, fillBlockName)

    def _saveBlocksLine(self, blockComp, dimId, line):
        saved = []
        for x, y, z in line:
            blockDict = blockComp.GetBlockNew((x, y, z), dimId)
            name = blockDict.get("name", "minecraft:air") if blockDict else "minecraft:air"
            saved.append((x, y, z, name))
        return saved

    def ExecuteCopy(self, playerId, pointA, pointB):
        x1, y1, z1 = pointA[0], pointA[1], pointA[2]
        x2, y2, z2 = pointB[0], pointB[1], pointB[2]
        dimId = pointA[3]

        minX = min(x1, x2)
        maxX = max(x1, x2)
        minY = min(y1, y2)
        maxY = max(y1, y2)
        minZ = min(z1, z2)
        maxZ = max(z1, z2)

        sx = maxX - minX + 1
        sy = maxY - minY + 1
        sz = maxZ - minZ + 1
        blockCount = sx * sy * sz
        print("[QuickBuild] ExecuteCopy area({},{},{}) to ({},{},{}) dim={} size={}x{}x{} count={}".format(minX, minY, minZ, maxX, maxY, maxZ, dimId, sx, sy, sz, blockCount))

        blockComp = self._getBlockComp()
        clipboard = []
        try:
            for x in range(minX, maxX + 1):
                for y in range(minY, maxY + 1):
                    for z in range(minZ, maxZ + 1):
                        blockDict = blockComp.GetBlockNew((x, y, z), dimId)
                        name = blockDict.get("name", "minecraft:air") if blockDict else "minecraft:air"
                        clipboard.append((x - minX, y - minY, z - minZ, name))
            self.playerClipboard[playerId] = {
                "blocks": clipboard,
                "size": (sx, sy, sz)
            }
            self._sendMsg(playerId, "复制完成! {}x{}x{} 共{}个方块".format(sx, sy, sz, blockCount))
            self.NotifyToClient(playerId, "QuickBuildPointRecordedEvent", {
                "pointIndex": 3, "x": sx, "y": sy, "z": sz, "blockName": str(blockCount)
            })
            print("[QuickBuild] Copy done! size={}x{}x{} count={}".format(sx, sy, sz, blockCount))
        except Exception as e:
            self._sendMsg(playerId, "复制出错: {}".format(str(e)))

    def ExecutePaste(self, playerId, pointA, pointB):
        if playerId not in self.playerClipboard or not self.playerClipboard[playerId]:
            self._sendMsg(playerId, "请先复制一个区域!")
            return

        clipboard = self.playerClipboard[playerId]
        blocks = clipboard.get("blocks", [])
        size = clipboard.get("size", (0, 0, 0))
        csx, csy, csz = size

        if not blocks:
            self._sendMsg(playerId, "剪贴板为空!")
            return

        x1, y1, z1 = pointA[0], pointA[1], pointA[2]
        x2, y2, z2 = pointB[0], pointB[1], pointB[2]
        dimId = pointA[3]

        minX = min(x1, x2)
        maxX = max(x1, x2)
        minY = min(y1, y2)
        maxY = max(y1, y2)
        minZ = min(z1, z2)
        maxZ = max(z1, z2)

        blockCount = (maxX - minX + 1) * (maxY - minY + 1) * (maxZ - minZ + 1)
        print("[QuickBuild] ExecutePaste area({},{},{}) to ({},{},{}) dim={}".format(minX, minY, minZ, maxX, maxY, maxZ, dimId))

        blockComp = self._getBlockComp()
        saved = self._saveBlocks(blockComp, dimId, minX, maxX, minY, maxY, minZ, maxZ)

        blockList = []
        for rx, ry, rz, name in blocks:
            tx = minX + rx
            ty = minY + ry
            tz = minZ + rz
            if tx <= maxX and ty <= maxY and tz <= maxZ:
                blockList.append((tx, ty, tz, name))

        self._startBatchTask(playerId, "paste", blockList, dimId, blockComp, saved)

    def _ensureChainTimer(self):
        if self.chainTimer is not None:
            return
        try:
            levelId = serverApi.GetLevelId()
            gameComp = serverApi.GetEngineCompFactory().CreateGame(levelId)
            self.chainTimer = gameComp.AddRepeatedTimer(0.15, self._chainMineTick)
            print("[QuickBuild] Chain timer started!")
        except Exception as e:
            print("[QuickBuild] Failed to start chain timer: {}".format(e))

    def OnChainConfig(self, args):
        playerId = args.get("playerId", "")
        width = args.get("width", 3)
        height = args.get("height", 3)
        depth = args.get("depth", 2)
        anchorX = args.get("anchorX", 0)
        anchorY = args.get("anchorY", 0)
        lockX = args.get("lockX", False)
        lockY = args.get("lockY", False)
        print("[QuickBuild] OnChainConfig player={} w={} h={} d={} ax={} ay={} lx={} ly={}".format(
            playerId, width, height, depth, anchorX, anchorY, lockX, lockY))
        self.playerChainConfig[playerId] = {
            "width": width, "height": height, "depth": depth,
            "anchorX": anchorX, "anchorY": anchorY,
            "lockX": lockX, "lockY": lockY
        }
        if playerId not in self.playerChainState:
            self.playerChainState[playerId] = {"active": False, "paused": False, "lastPos": None}
        state = self.playerChainState[playerId]
        state["active"] = True
        state["paused"] = False
        self._ensureChainTimer()
        self._sendMsg(playerId, "连锁开采已开启! {}x{}x{}".format(width, height, depth))

    def OnChainStop(self, args):
        playerId = args.get("playerId", "")
        print("[QuickBuild] OnChainStop player={}".format(playerId))
        if playerId in self.playerChainConfig:
            del self.playerChainConfig[playerId]
        if playerId in self.playerChainState:
            self.playerChainState[playerId]["active"] = False
            self.playerChainState[playerId]["paused"] = False

    def OnChainPause(self, args):
        playerId = args.get("playerId", "")
        paused = args.get("paused", True)
        print("[QuickBuild] OnChainPause player={} paused={}".format(playerId, paused))
        if playerId in self.playerChainState:
            self.playerChainState[playerId]["paused"] = paused

    def _chainMineTick(self):
        try:
            for playerId in list(self.playerChainConfig.keys()):
                config = self.playerChainConfig.get(playerId)
                if not config:
                    continue
                state = self.playerChainState.get(playerId)
                if not state or not state.get("active") or state.get("paused"):
                    continue
                try:
                    posComp = serverApi.GetEngineCompFactory().CreatePos(playerId)
                    pos = posComp.GetFootPos()
                    if not pos:
                        continue
                    px = int(pos[0])
                    py = int(pos[1])
                    pz = int(pos[2])
                except Exception as e:
                    print("[QuickBuild] Failed to get player pos: {}".format(e))
                    continue
                try:
                    dimComp = serverApi.GetEngineCompFactory().CreateDimension(playerId)
                    dimId = dimComp.GetEntityDimensionId() if dimComp else 0
                except:
                    dimId = 0
                lastPos = state.get("lastPos")
                if lastPos and lastPos == (px, py, pz):
                    continue
                if lastPos:
                    movedX = (px != lastPos[0])
                    movedZ = (pz != lastPos[2])
                    if config.get("lockX") and not movedX:
                        continue
                    if config.get("lockY") and not movedZ:
                        continue
                width = config.get("width", 3)
                height = config.get("height", 3)
                depth = config.get("depth", 2)
                anchorX = config.get("anchorX", 0)
                anchorY = config.get("anchorY", 0)
                minX = px - anchorX
                maxX = px + (width - 1 - anchorX)
                minY = py - (height - 1 - anchorY)
                maxY = py + anchorY
                minZ = pz
                maxZ = pz + depth - 1

                chainBatch = state.get("chainBatch")
                if chainBatch and chainBatch["pos"] == (px, py, pz, dimId):
                    sx, sy, sz, si, saved = chainBatch["sx"], chainBatch["sy"], chainBatch["sz"], chainBatch["si"], chainBatch["saved"]
                    blockComp = self._getBlockComp()
                    count = 0
                    idx = si
                    for y in range(sy, sy + height):
                        for z in range(sz, sz + depth):
                            for x in range(sx, sx + width):
                                if idx > 0:
                                    idx -= 1
                                    continue
                                if count >= BATCH_SIZE:
                                    state["chainBatch"] = {"pos": (px, py, pz, dimId), "sx": sx, "sy": sy, "sz": sz, "si": si + count, "saved": saved}
                                    break
                                blockDict = blockComp.GetBlockNew((x, y, z), dimId)
                                name = blockDict.get("name", "minecraft:air") if blockDict else "minecraft:air"
                                if name != "minecraft:air":
                                    saved.append((x, y, z, name))
                                    blockComp.SetBlockNew((x, y, z), {"name": "minecraft:air"}, dimensionId=dimId)
                                count += 1
                            if count >= BATCH_SIZE:
                                break
                        if count >= BATCH_SIZE:
                            break
                    if count >= BATCH_SIZE:
                        continue
                    if saved:
                        if playerId not in self.playerChainHistory:
                            self.playerChainHistory[playerId] = []
                        self.playerChainHistory[playerId].append({"saved": saved, "dimId": dimId})
                    state["chainBatch"] = None
                    state["lastPos"] = (px, py, pz)
                    continue

                blockComp = self._getBlockComp()
                saved = []
                totalBlocks = width * height * depth
                if totalBlocks > BATCH_SIZE:
                    state["chainBatch"] = {"pos": (px, py, pz, dimId), "sx": minX, "sy": minY, "sz": minZ, "si": 0, "saved": []}
                    continue
                for x in range(minX, maxX + 1):
                    for y in range(minY, maxY + 1):
                        for z in range(minZ, maxZ + 1):
                            blockDict = blockComp.GetBlockNew((x, y, z), dimId)
                            name = blockDict.get("name", "minecraft:air") if blockDict else "minecraft:air"
                            if name != "minecraft:air":
                                saved.append((x, y, z, name))
                                blockComp.SetBlockNew((x, y, z), {"name": "minecraft:air"}, dimensionId=dimId)
                if saved:
                    if playerId not in self.playerChainHistory:
                        self.playerChainHistory[playerId] = []
                    self.playerChainHistory[playerId].append({"saved": saved, "dimId": dimId})
                state["lastPos"] = (px, py, pz)
        except Exception as e:
            print("[QuickBuild] _chainMineTick error: {}".format(e))

    def OnUndo(self, args):
        playerId = args.get("playerId", "")
        print("[QuickBuild] Server OnUndo called! playerId={}".format(playerId))

        if playerId in self.playerChainHistory and self.playerChainHistory[playerId]:
            chainHistory = self.playerChainHistory[playerId]
            lastChainOp = chainHistory.pop()
            saved = lastChainOp.get("saved", [])
            dimId = lastChainOp.get("dimId", 0)
            if saved:
                blockComp = self._getBlockComp()
                try:
                    count = self._restoreBlocks(blockComp, dimId, saved)
                    self._sendMsg(playerId, "撤销连锁开采! 恢复 {} 个方块".format(count))
                    self.NotifyToClient(playerId, "QuickBuildUndoDoneEvent", {
                        "message": "撤销连锁开采! 恢复 {} 个方块".format(count)
                    })
                    print("[QuickBuild] ChainUndo done! count={}".format(count))
                    return
                except Exception as e:
                    self._sendMsg(playerId, "撤销出错: {}".format(str(e)))
                    return

        if playerId not in self.playerLastOp:
            self._sendMsg(playerId, "没有可撤销的操作!")
            return

        op = self.playerLastOp[playerId]
        saved = op.get("saved", [])
        dimId = op.get("dimId", 0)
        opType = op.get("type", "")

        if not saved:
            self._sendMsg(playerId, "没有可撤销的操作!")
            return

        blockComp = self._getBlockComp()
        try:
            count = self._restoreBlocks(blockComp, dimId, saved)
            del self.playerLastOp[playerId]
            self._sendMsg(playerId, "撤销成功! 恢复 {} 个方块".format(count))
            self.NotifyToClient(playerId, "QuickBuildUndoDoneEvent", {
                "message": "撤销成功! 恢复 {} 个方块".format(count)
            })
            print("[QuickBuild] Undo done! type={} count={}".format(opType, count))
        except Exception as e:
            self._sendMsg(playerId, "撤销出错: {}".format(str(e)))