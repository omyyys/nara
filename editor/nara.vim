if exists("b:current_syntax")
  finish
endif

syntax iskeyword @,48-57,_,&,?,!,$,(,),@-@,.,+,-,/,*,:

syntax keyword NaraKeywords if then elif else while for do break continue
syntax keyword NaraKeywords func functype typealias namespace private return struct include define const declare let var end in
syntax keyword NaraStdOps print swap dup drop over reach argc argv envp ?? !! ()
syntax match NaraStdOps /\<__syscall[0-6]__\>/
syntax match NaraStdOps /\<__builtin_\k*/
syntax keyword NaraOperator b+ b- b* b/ c+ c- c* c/ c*s
syntax match NaraOperator #\S\@<![+*/%=!<>&|^~-]\{1,2}\ze\%(\s\|;\|$\)#
syntax match NaraOperator /\<b\%(!=\|=\|[<>]=\=\)/
syntax keyword NaraConstant true false NULL STDIN STDOUT STDERR
syntax match NaraConstant /\<SYS_[A-Z0-9_]\+\>/

syntax keyword NaraTypeNames int8 int16 int32 int64 uint8 uint16 uint32 uint64
syntax keyword NaraTypeNames float64 char ptr string bool any
syntax keyword NaraTypeNames sizeof(int8) sizeof(int16) sizeof(int32) sizeof(int64)
syntax keyword NaraTypeNames sizeof(uint8) sizeof(uint16) sizeof(uint32) sizeof(uint64)
syntax keyword NaraTypeNames sizeof(float64) sizeof(ptr) sizeof(char)
syntax match NaraTypeNames #\<\%(\%(ptr@\)\+\|sizeof@\)[[:alpha:]_][[:alnum:]_&?!$()+/*@:-]*\>#
syntax match NaraTypeNames #[^[:space:]@]\@1<=@[[:alpha:]_][[:alnum:]_&?!$()+/*@:-]*\>#

syntax match NaraCommentLine /;.*/

syntax region NaraStringLit start=/"/ skip=/\\./ end=/"/
syntax region NaraCharLit   start=/'/ skip=/\\./ end=/'/

syntax match NaraEscapes display contained containedin=NaraStringLit /\\\%([ntr0\\"]\|x\x\x\)/
syntax match NaraEscapes display contained containedin=NaraCharLit /\\[ntr0\\']/

syntax match NaraNumber /\<-\=0x\x\+\>/
syntax match NaraNumber /\<-\=\d\+\%(\.\d\+\)\=\%([eE][+-]\=\d\+\)\=\>/

highlight default link NaraKeywords Keyword
highlight default NaraStdOps ctermfg=Yellow guifg=#dccd79
highlight default link NaraOperator Operator
highlight default link NaraConstant Constant
highlight default link NaraCommentLine Comment
highlight default link NaraStringLit String
highlight default link NaraCharLit Character
highlight default link NaraEscapes SpecialChar
highlight default link NaraNumber Number
highlight default NaraTypeNames ctermfg=Cyan guifg=#36bcb0

let b:current_syntax = "nara"
