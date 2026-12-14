from django.http import JsonResponse,FileResponse,HttpResponseNotFound,StreamingHttpResponse
from django.urls import re_path
from .standalone import dispatch,static_file
from .core import init
from . import media,core
init()
from .telemetry import start_worker
start_worker()
def view(request):
 path=request.path
 if path.startswith('/api/media/'):
  token=request.COOKIES.get('toms_session','');name=path.removeprefix('/api/media/').strip('/')
  try:
   if name=='list' and request.method=='GET':return JsonResponse(media.list_media(token,request.GET.get('site','')))
   if name=='upload' and request.method=='POST':
    core.require(request.headers.get('X-TOMS-Request')=='1');core.require(0<int(request.headers.get('Content-Length',0))<=media.MAX_BYTES,'Media exceeds 64 MiB.',413)
    return JsonResponse(media.store(token,request.headers.get('X-CSRF-Token',''),request.GET,request.content_type,request.body))
   if request.method=='GET' and name.startswith('file/'):
    file,start,length,status,headers=media.open_media(token,name.split('/')[1],request.headers.get('Range',''),request.GET.get('download')=='1');return StreamingHttpResponse(media.chunks(file,start,length),status=status,headers=headers)
   raise core.Error('Unknown media endpoint.',404)
  except core.Error as e:return JsonResponse({'error':str(e)},status=e.status)
  except (ValueError,TypeError,KeyError,OverflowError):return JsonResponse({'error':'Invalid media request.'},status=400)
 if path.startswith('/api/'):
  if request.method not in ('GET','POST'):return JsonResponse({'error':'Method not allowed.'},status=405)
  if len(request.body)>2_000_000:return JsonResponse({'error':'Request too large.'},status=413)
  data,status,token=dispatch(path,request.method,request.body,request.headers.get('Cookie'),request.headers)
  res=JsonResponse(data,status=status);res['Cache-Control']='no-store'
  if token is not None:
   name,scope=('toms_controller','/api/controller/') if path.startswith('/api/controller/') else ('toms_session','/')
   if token:res.set_cookie(name,token,path=scope,httponly=True,samesite='Strict')
   else:res.delete_cookie(name,path=scope,samesite='Strict')
  return res
 p=static_file(path) if request.method=='GET' else None
 if not p:return HttpResponseNotFound()
 res=FileResponse(p.open('rb'))
 if path in ('/','/index.html','/platform/login/','/platform/login/index.html','/customer/login/','/customer/login/index.html'):res['Cache-Control']='no-store'
 return res
urlpatterns=[re_path(r'^.*$',view)]
