import ctypes
import os
import pathlib
import sys

# =========================
# Constantes
# =========================

BLOCK_FLAG_IS_REMOVABLE = 1 << 0
PARTITION_TYPE_UNKNOWN = 0
PARTITION_TYPE_GPT = 1
PARTITION_TYPE_MBR = 2

# =========================
# Estruturas C
# =========================

class GPT_Partition_Entry(ctypes.Structure):
    _fields_ = [
        ("partitionTypeGuid", ctypes.c_uint8 * 16),
        ("uniquePartitionGuid", ctypes.c_uint8 * 16),
        ("startingLba", ctypes.c_uint64),
        ("endingLba", ctypes.c_uint64),
        ("attributes", ctypes.c_uint64),
        ("name", ctypes.c_uint16 * 36),
    ]


class MBR_Partition_Entry(ctypes.Structure):
    _fields_ = [
        ("status", ctypes.c_uint8),
        ("firstCHS", ctypes.c_uint8 * 3),
        ("partitionType", ctypes.c_uint8),
        ("lastCHS", ctypes.c_uint8 * 3),
        ("firstLBA", ctypes.c_uint32),
        ("sectors", ctypes.c_uint32),
    ]


class PartitionMeta(ctypes.Union):
    _fields_ = [
        ("gpt", GPT_Partition_Entry),
        ("mbr", MBR_Partition_Entry),
    ]


class Partition(ctypes.Structure):
    _fields_ = [
        ("path", ctypes.c_char_p),
        ("mountPoint", ctypes.c_char_p),
        ("lbaSize", ctypes.POINTER(ctypes.c_uint32)),
        ("freeSpace", ctypes.c_uint64),
        ("partitionMeta", PartitionMeta),
    ]


class BlockDevice(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("partitions", ctypes.POINTER(Partition)),
        ("lbaSize", ctypes.c_uint32),
        ("size", ctypes.c_uint64),
        ("partitionCount", ctypes.c_int8),
        ("flags", ctypes.c_int8),
        ("path", ctypes.c_char_p),
        ("signature", ctypes.c_void_p),
    ]


class LibSpecialDriveStruct(ctypes.Structure):
    _fields_ = [
        ("commonBlockDevices", ctypes.POINTER(BlockDevice)),
        ("commonBlockDeviceCount", ctypes.c_size_t),
        ("specialBlockDevices", ctypes.POINTER(BlockDevice)),
        ("specialBlockDeviceCount", ctypes.c_size_t),
    ]


# =========================
# Funções Auxiliares
# =========================

def format_bytes(size: int) -> str:
    """Converte valores em bytes para formato legível (KB, MB, GB, TB)."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} PB"


# =========================
# Wrapper da Biblioteca
# =========================

class LibSpecialDrive:
    def __init__(self, lib_name: str = "libSpecialDrive"):
        self.lib = None
        self._load_library(lib_name)
        self._define_signatures()
        self._handle = self.lib.LibSpecialDriveGet()

        if not self._handle:
            raise RuntimeError("Falha ao inicializar o manipulador LibSpecialDrive.")

    def _load_library(self, name: str):
        if os.name == "nt":
            filename = f"{name}.dll"
        elif os.name == "posix":
            filename = f"{name}.so" if os.uname().sysname == "Linux" else f"{name}.dylib"
        else:
            raise RuntimeError("Sistema operacional não suportado.")

        full_path = pathlib.Path(filename).resolve()
        self.lib = ctypes.CDLL(str(full_path))

    def _define_signatures(self):
        self.lib.LibSpecialDriveGet.restype = ctypes.POINTER(LibSpecialDriveStruct)
        self.lib.LibSpecialDriveGenUUIDString.argtypes = [ctypes.POINTER(ctypes.c_uint8)]
        self.lib.LibSpecialDriveGenUUIDString.restype = ctypes.c_void_p
        
        self.lib.LibSpecialDriveMark.argtypes = [ctypes.POINTER(LibSpecialDriveStruct), ctypes.c_int]
        self.lib.LibSpecialDriveMark.restype = ctypes.c_bool
        
        self.lib.LibSpecialDriveUnmark.argtypes = [ctypes.POINTER(LibSpecialDriveStruct), ctypes.c_int]
        self.lib.LibSpecialDriveUnmark.restype = ctypes.c_bool
        
        self.lib.LibSpecialDriveReload.argtypes = [ctypes.POINTER(LibSpecialDriveStruct)]
        self.lib.LibSpecialDriveReload.restype = ctypes.c_bool
        
        self.lib.LibSpecialDriveDestroy.argtypes = [ctypes.POINTER(ctypes.POINTER(LibSpecialDriveStruct))]
        self.lib.LibSpecialDriveDestroy.restype = None
        
        self.lib.LibSpecialDriveFree.argtypes = [ctypes.c_void_p]
        self.lib.LibSpecialDriveFree.restype = None

    def reload_devices(self) -> bool:
        return self.lib.LibSpecialDriveReload(self._handle)

    def mark(self, idx: int) -> bool:
        return self.lib.LibSpecialDriveMark(self._handle, idx)

    def unmark(self, idx: int) -> bool:
        return self.lib.LibSpecialDriveUnmark(self._handle, idx)

    def gen_uuid(self, guid_ptr) -> str:
        if not guid_ptr:
            return "N/A"
        raw_ptr = self.lib.LibSpecialDriveGenUUIDString(guid_ptr)
        if not raw_ptr:
            return "N/A"

        c_str = ctypes.cast(raw_ptr, ctypes.c_char_p).value
        result = c_str.decode("utf-8") if c_str else ""
        self.lib.LibSpecialDriveFree(raw_ptr)
        return result

    def get_common_drives(self):
        if not self._handle or not self._handle.contents.commonBlockDevices:
            return
        struct_data = self._handle.contents
        for i in range(struct_data.commonBlockDeviceCount):
            yield struct_data.commonBlockDevices[i]

    def get_special_drives(self):
        if not self._handle or not self._handle.contents.specialBlockDevices:
            return
        struct_data = self._handle.contents
        for i in range(struct_data.specialBlockDeviceCount):
            yield struct_data.specialBlockDevices[i]

    def get_partitions(self, blk: BlockDevice):
        if not blk.partitions or blk.partitionCount <= 0:
            return
        for i in range(blk.partitionCount):
            yield blk.partitions[i]

    def print_list_partition(self, blk: BlockDevice):
        if not blk.partitions or blk.partitionCount <= 0:
            return

        p_type = "GPT" if blk.type == PARTITION_TYPE_GPT else "MBR"
        print(f"\tTabela de Partições: {p_type}")

        for i, part in enumerate(self.get_partitions(blk)):
            mount = part.mountPoint.decode("utf-8") if part.mountPoint else "N/A"
            path_str = part.path.decode("utf-8") if part.path else "N/A"
            free_str = format_bytes(part.freeSpace)

            print(f"\tPartição {i}:")
            print(f"\t\tPonto de Montagem: {mount}")
            if blk.type == PARTITION_TYPE_GPT:
                uuid = self.gen_uuid(part.partitionMeta.gpt.uniquePartitionGuid)
                print(f"\t\tUUID: {uuid}")
            print(f"\t\tCaminho do Volume: {path_str}")
            print(f"\t\tEspaço Livre: {free_str} ({part.freeSpace} bytes)")

    def print_list_block(self, list_partitions: bool = True, hide_blocks: bool = False):
        for i, cd in enumerate(self.get_common_drives()):
            if not hide_blocks:
                path = cd.path.decode("utf-8") if cd.path else "N/A"
                removable = "Sim" if (cd.flags & BLOCK_FLAG_IS_REMOVABLE) else "Não"
                print(f"Dispositivo Comum {i}: {path} | Tamanho: {format_bytes(cd.size)} | Removível: {removable}")
            if list_partitions:
                self.print_list_partition(cd)

        for i, sd in enumerate(self.get_special_drives()):
            if not hide_blocks:
                path = sd.path.decode("utf-8") if sd.path else "N/A"
                removable = "Sim" if (sd.flags & BLOCK_FLAG_IS_REMOVABLE) else "Não"
                print(f"Dispositivo Especial {i}: {path} | Tamanho: {format_bytes(sd.size)} | Removível: {removable}")

                if sd.signature:
                    sig_ptr = ctypes.cast(sd.signature, ctypes.POINTER(ctypes.c_uint8 * 440))
                    uuid_ptr = ctypes.cast(sig_ptr.contents[22:38], ctypes.POINTER(ctypes.c_uint8))
                    print(f"\tUUID Especial: {self.gen_uuid(uuid_ptr)}")

            if list_partitions:
                self.print_list_partition(sd)

    def __del__(self):
        if getattr(self, "_handle", None) and getattr(self, "lib", None):
            self.lib.LibSpecialDriveDestroy(ctypes.byref(self._handle))
            self._handle = None


# =========================
# Utilitários CLI
# =========================

def print_help(prog_name: str):
    print(f"""Uso: {prog_name} [opções]

Opções:
  -a             Listar blocos e partições
  -b             Listar apenas os dispositivos de bloco
  -p             Listar apenas as partições
  -r             Recarregar os dispositivos
  -m <id>        Marcar bloco comum com índice <id> como especial
  -u <id>        Desmarcar bloco especial com índice <id>
  -h             Mostrar esta ajuda""")


# =========================
# Programa Principal
# =========================

def main():
    args = sys.argv
    if len(args) == 1:
        print_help(args[0])
        return

    try:
        drv = LibSpecialDrive()
    except Exception as e:
        print(f"Erro ao carregar a biblioteca: {e}")
        sys.exit(1)

    i = 1
    while i < len(args):
        arg = args[i]

        if arg == "-a":
            drv.print_list_block(list_partitions=True, hide_blocks=False)
        elif arg == "-b":
            drv.print_list_block(list_partitions=False, hide_blocks=False)
        elif arg == "-p":
            drv.print_list_block(list_partitions=True, hide_blocks=True)
        elif arg == "-r":
            drv.reload_devices()
            print("Dispositivos recarregados com sucesso.")
        elif arg == "-m" and i + 1 < len(args):
            i += 1
            res = drv.mark(int(args[i]))
            print(f"Marcação: {'Sucesso' if res else 'Falha'}")
        elif arg == "-u" and i + 1 < len(args):
            i += 1
            res = drv.unmark(int(args[i]))
            print(f"Desmarcação: {'Sucesso' if res else 'Falha'}")
        elif arg == "-h":
            print_help(args[0])
        else:
            print(f"Opção inválida: {arg}")
            print_help(args[0])
            break
        i += 1


if __name__ == "__main__":
    main()