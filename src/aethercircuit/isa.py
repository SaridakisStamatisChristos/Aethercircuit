"""Versioned AC-8v2 / AC-16v1 instruction format and inert two-pass assembler."""
import re
from .logic import integer

OPS=("NOP","LDI","MOV","ADD","SUB","AND","XOR","LOAD","STORE","JMP","JZ","PUSH","POP","CALL","RET","HALT")
REG_IMM={"LDI","LOAD","STORE"}
REG_REG={"MOV","ADD","SUB","AND","XOR"}
ADDR={"JMP","JZ","CALL"}
REG={"PUSH","POP"}
ID=re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}\Z")

def word_width(width):
    if width not in (8,16) or type(width) is not int:raise ValueError("word width must be 8 or 16")
    return width+8

def encode(width,op,ra=0,rb=0,imm=0):
    word_width(width)
    if op not in OPS:raise ValueError("unknown opcode")
    integer(ra,0,3,"ra");integer(rb,0,3,"rb");integer(imm,0,(1<<width)-1,"immediate")
    if op in REG_IMM:
        if rb or op!="LDI" and imm>255:raise ValueError("reserved field or address")
    elif op in REG_REG:
        if imm:raise ValueError("reserved immediate")
    elif op in ADDR:
        if ra or rb or imm>255:raise ValueError("reserved register or address")
    elif op in REG:
        if rb or imm:raise ValueError("reserved field")
    elif ra or rb or imm:raise ValueError("reserved fields must be zero")
    return (OPS.index(op)<<(width+4))|(ra<<(width+2))|(rb<<width)|imm

def decode(width,word):
    integer(word,0,(1<<word_width(width))-1,"instruction word")
    op=OPS[word>>(width+4)];ra=(word>>(width+2))&3;rb=(word>>width)&3;imm=word&((1<<width)-1)
    if encode(width,op,ra,rb,imm)!=word:raise ValueError("invalid instruction encoding")
    return {"op":op,"ra":ra,"rb":rb,"imm":imm}

def _number(text,labels):
    if text in labels:return labels[text]
    if re.fullmatch(r"0[xX][0-9a-fA-F]{1,8}",text):return int(text,16)
    if re.fullmatch(r"0[bB][01]{1,32}",text):return int(text,2)
    if re.fullmatch(r"[0-9]{1,10}",text):return int(text,10)
    raise ValueError(f"unknown label or literal {text!r}")

def _reg(text):
    if not re.fullmatch(r"[rR][0-3]",text):raise ValueError("expected R0..R3")
    return int(text[1])

def assemble(source,width=8):
    word_width(width)
    if not isinstance(source,str) or len(source.encode("utf-8"))>65536:raise ValueError("assembly source cap")
    labels={};rows=[];pc=0
    for line,raw in enumerate(source.splitlines(),1):
        text=raw.split(";",1)[0].strip()
        if not text:continue
        if ":" in text:
            label,text=map(str.strip,text.split(":",1))
            if not ID.fullmatch(label) or label in labels or pc>255:raise ValueError(f"line {line}: invalid/duplicate label")
            labels[label]=pc
            if not text:continue
        if pc>=256:raise ValueError("program memory cap")
        rows.append((pc,line,text));pc+=1
    words=[];source_map={}
    for pc,line,text in rows:
        try:
            parts=text.split(None,1);op=parts[0].upper();args=[x.strip() for x in parts[1].split(",")] if len(parts)>1 else []
            if op==".WORD" and len(args)==1:word=integer(_number(args[0],labels),0,(1<<word_width(width))-1,"raw word")
            elif op in REG_IMM and len(args)==2:word=encode(width,op,_reg(args[0]),imm=_number(args[1],labels))
            elif op in REG_REG and len(args)==2:word=encode(width,op,_reg(args[0]),_reg(args[1]))
            elif op in ADDR and len(args)==1:word=encode(width,op,imm=_number(args[0],labels))
            elif op in REG and len(args)==1:word=encode(width,op,_reg(args[0]))
            elif op in OPS and op not in REG_IMM|REG_REG|ADDR|REG and not args:word=encode(width,op)
            else:raise ValueError("unknown instruction or operand count")
        except ValueError as e:raise ValueError(f"line {line}: {e}") from e
        words.append(word);source_map[str(pc)]={"line":line,"source":text}
    if not words:raise ValueError("empty program")
    return {"isa":"ac8-v2" if width==8 else "ac16-v1","width":width,"words":words,"labels":labels,"source_map":source_map}

def disassemble(words,width=8):
    lines=[]
    for word in words:
        integer(word,0,(1<<word_width(width))-1,"word")
        try:d=decode(width,word)
        except ValueError:lines.append(f".word 0x{word:x}");continue
        op=d["op"];ra,rb,imm=d["ra"],d["rb"],d["imm"]
        tail=f" R{ra}, {imm}" if op in REG_IMM else f" R{ra}, R{rb}" if op in REG_REG else f" {imm}" if op in ADDR else f" R{ra}" if op in REG else ""
        lines.append(op+tail)
    return "\n".join(lines)+"\n"
